import uuid
from datetime import datetime, timezone
from typing import List, Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Order, Product, Shop
from app.schemas import OrderCreate, OrderOut, OrderPayRequest, OrderStatusPatch

router = APIRouter(prefix="/api/orders", tags=["Instant Orders [MOCK]"])

DEMO_UPI_PAYEE = "demo.not.real@mock"


def _upi_uri(order: Order, shop_name: str) -> Optional[str]:
    if order.payment_status == "PAID":
        return None
    rupees, paise = divmod(order.total_paise, 100)
    return (
        f"upi://pay?pa={DEMO_UPI_PAYEE}&pn={quote(f'{shop_name} (Demo)')}"
        f"&am={rupees}.{paise:02d}&cu=INR&tn={quote(f'MitraLocal {order.order_code}')}"
    )


def _order_out(order: Order, shop: Shop) -> OrderOut:
    return OrderOut(
        id=order.id,
        order_code=order.order_code,
        shop_id=order.shop_id,
        shop_name=shop.name,
        shop_eta_mins=shop.eta_mins,
        customer_name=order.customer_name,
        customer_phone=order.customer_phone,
        locality=order.locality,
        delivery_address=order.delivery_address,
        items_json=order.items_json,
        subtotal_paise=order.subtotal_paise,
        delivery_fee_paise=order.delivery_fee_paise,
        total_paise=order.total_paise,
        payment_status=order.payment_status,
        order_status=order.order_status,
        upi_uri=_upi_uri(order, shop.name),
        payment_mode=settings.ENV,
        created_at=order.created_at.isoformat() if order.created_at else None,
        paid_at=order.paid_at.isoformat() if order.paid_at else None,
    )


@router.get("", response_model=List[OrderOut])
def list_orders(
    shop_id: Optional[int] = Query(None),
    customer_phone: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    q = db.query(Order, Shop).join(Shop, Order.shop_id == Shop.id)
    if shop_id is not None:
        q = q.filter(Order.shop_id == shop_id)
    if customer_phone:
        q = q.filter(Order.customer_phone == customer_phone.strip())
    rows = q.order_by(Order.created_at.desc(), Order.id.desc()).limit(50).all()
    return [_order_out(o, s) for o, s in rows]


@router.post("", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def create_order(payload: OrderCreate, db: Session = Depends(get_db)):
    """Create an instant quick-commerce order with atomic stock checks & idempotency."""
    existing = db.query(Order).filter(Order.idempotency_key == payload.idempotency_key).first()
    if existing:
        shop = db.query(Shop).filter(Shop.id == existing.shop_id).one()
        return _order_out(existing, shop)

    shop = db.query(Shop).filter(Shop.id == payload.shop_id).first()
    if not shop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")
    if not shop.is_open:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"{shop.name} is currently closed.")

    line_items = []
    subtotal_paise = 0

    try:
        for req_item in payload.items:
            product = db.query(Product).filter(Product.id == req_item.product_id, Product.shop_id == shop.id).first()
            if not product or not product.is_available:
                raise HTTPException(status_code=409, detail="One or more items are unavailable right now.")

            # Atomic conditional decrement prevents overselling under concurrency
            claimed = db.execute(
                update(Product)
                .where(
                    Product.id == product.id,
                    Product.shop_id == shop.id,
                    Product.is_available.is_(True),
                    Product.stock_qty >= req_item.qty,
                )
                .values(stock_qty=Product.stock_qty - req_item.qty)
                .execution_options(synchronize_session=False)
            )
            if claimed.rowcount != 1:
                db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Not enough stock for {product.name}.",
                )

            line_total = product.price_paise * req_item.qty
            subtotal_paise += line_total
            line_items.append({
                "product_id": product.id,
                "name": product.name,
                "unit_label": product.unit_label,
                "qty": req_item.qty,
                "unit_price_paise": product.price_paise,
                "line_total_paise": line_total,
                "emoji": product.emoji,
            })

        # Free delivery for Lodha Heaven hyperlocal orders >= ₹99 (9900 paise), else ₹15 (1500 paise)
        delivery_fee_paise = 0 if subtotal_paise >= 9900 else 1500
        total_paise = subtotal_paise + delivery_fee_paise

        order = Order(
            order_code=f"ML-{uuid.uuid4().hex[:6].upper()}",
            shop_id=shop.id,
            customer_name=payload.customer_name.strip(),
            customer_phone=payload.customer_phone.strip(),
            locality=payload.locality.strip(),
            delivery_address=payload.delivery_address.strip(),
            items_json=line_items,
            subtotal_paise=subtotal_paise,
            delivery_fee_paise=delivery_fee_paise,
            total_paise=total_paise,
            payment_status="PENDING",
            order_status="PLACED",
            idempotency_key=payload.idempotency_key,
        )
        db.add(order)
        db.commit()
        db.refresh(order)
        return _order_out(order, shop)
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        existing = db.query(Order).filter(Order.idempotency_key == payload.idempotency_key).first()
        if existing:
            return _order_out(existing, shop)
        raise HTTPException(status_code=409, detail="Order conflict, please retry.")


@router.post("/{order_code}/pay", response_model=OrderOut)
def pay_order_mock(order_code: str, payload: OrderPayRequest, db: Session = Depends(get_db)):
    if settings.ENV.lower() == "production":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Mock payment disabled in production.")

    order = db.query(Order).filter(Order.order_code == order_code).first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    shop = db.query(Shop).filter(Shop.id == order.shop_id).one()
    if order.payment_status == "PAID":
        return _order_out(order, shop)

    order.payment_status = "PAID"
    order.order_status = "CONFIRMED"
    order.mock_upi_ref = payload.event_id
    order.paid_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(order)
    return _order_out(order, shop)


@router.patch("/{order_code}/status", response_model=OrderOut)
def update_order_status(order_code: str, payload: OrderStatusPatch, db: Session = Depends(get_db)):
    order = db.query(Order).filter(Order.order_code == order_code).first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    order.order_status = payload.order_status
    db.commit()
    db.refresh(order)
    shop = db.query(Shop).filter(Shop.id == order.shop_id).one()
    return _order_out(order, shop)
