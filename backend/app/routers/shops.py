import re
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Order, Product, Shop
from app.schemas import BulkProductsRequest, ProductCreate, ProductOut, ProductPatch, ShopCreate, ShopOut, ShopPatch

router = APIRouter(prefix="/api", tags=["Shops & Catalog"])


def _slugify(name: str) -> str:
    cleaned = re.sub(r"[^\w\s-]", "", name.lower().strip())
    return f"{re.sub(r'[-\s]+', '-', cleaned)}-{uuid.uuid4().hex[:5]}"


def shop_to_out(shop: Shop, db: Session) -> ShopOut:
    count = db.query(Product).filter(Product.shop_id == shop.id).count()
    order_count = db.query(Order).filter(Order.shop_id == shop.id).count()
    revenue_paise = (
        db.query(func.coalesce(func.sum(Order.total_paise), 0))
        .filter(Order.shop_id == shop.id, Order.payment_status == "PAID")
        .scalar()
    ) or 0
    return ShopOut(
        id=shop.id,
        name=shop.name,
        slug=shop.slug,
        owner_name=shop.owner_name,
        phone=shop.phone,
        locality=shop.locality,
        address=shop.address,
        category=shop.category,
        eta_mins=shop.eta_mins,
        paytm_upi_id=shop.paytm_upi_id,
        mitra_merchant_id=shop.mitra_merchant_id,
        mitra_campaign_slug=shop.mitra_campaign_slug,
        is_open=shop.is_open,
        approval_status=shop.approval_status or "APPROVED",
        is_featured=bool(shop.is_featured),
        rating_tenths=shop.rating_tenths,
        badge_text=shop.badge_text,
        product_count=count,
        order_count=order_count,
        revenue_paise=int(revenue_paise),
        created_at=shop.created_at.isoformat() if shop.created_at else None,
    )


def product_to_out(p: Product, shop: Shop) -> ProductOut:
    return ProductOut(
        id=p.id,
        shop_id=p.shop_id,
        shop_name=shop.name,
        shop_locality=shop.locality,
        shop_eta_mins=shop.eta_mins,
        shop_is_open=shop.is_open,
        name=p.name,
        category=p.category,
        unit_label=p.unit_label,
        price_paise=p.price_paise,
        mrp_paise=p.mrp_paise,
        stock_qty=p.stock_qty,
        is_available=p.is_available,
        emoji=p.emoji,
        image_url=p.image_url,
        description=p.description,
    )


@router.get("/shops", response_model=List[ShopOut])
def list_shops(
    locality: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    include_unapproved: bool = Query(False),
    db: Session = Depends(get_db),
):
    q = db.query(Shop)
    if not include_unapproved:
        q = q.filter(Shop.approval_status == "APPROVED")
    if locality and locality != "All":
        q = q.filter(Shop.locality == locality)
    if category and category != "All":
        q = q.filter(Shop.category == category)
    shops = q.order_by(Shop.is_featured.desc(), Shop.is_open.desc(), Shop.eta_mins.asc(), Shop.id.asc()).all()
    return [shop_to_out(s, db) for s in shops]


@router.post("/shops", response_model=ShopOut, status_code=status.HTTP_201_CREATED)
def register_shop(payload: ShopCreate, db: Session = Depends(get_db)):
    """Self-onboarding for a local shopkeeper (e.g. Lodha Heaven shop with Paytm UPI)."""
    shop = Shop(
        name=payload.name.strip(),
        slug=_slugify(payload.name),
        owner_name=payload.owner_name.strip(),
        phone=payload.phone.strip(),
        locality=payload.locality.strip(),
        address=payload.address.strip(),
        category=payload.category.strip(),
        eta_mins=payload.eta_mins,
        paytm_upi_id=payload.paytm_upi_id.strip(),
        mitra_merchant_id=payload.mitra_merchant_id,
        mitra_campaign_slug=payload.mitra_campaign_slug.strip() if payload.mitra_campaign_slug else None,
        is_open=True,
        approval_status="APPROVED",
        is_featured=False,
        rating_tenths=48,
        badge_text=(payload.badge_text or f"{payload.eta_mins}-min Local Delivery").strip(),
    )
    db.add(shop)
    db.commit()
    db.refresh(shop)
    return shop_to_out(shop, db)


@router.patch("/shops/{shop_id}", response_model=ShopOut)
def update_shop(shop_id: int, payload: ShopPatch, db: Session = Depends(get_db)):
    shop = db.query(Shop).filter(Shop.id == shop_id).first()
    if not shop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(shop, field, val)
    db.commit()
    db.refresh(shop)
    return shop_to_out(shop, db)


@router.get("/products", response_model=List[ProductOut])
def list_products(
    shop_id: Optional[int] = Query(None),
    category: Optional[str] = Query(None),
    locality: Optional[str] = Query(None),
    q: Optional[str] = Query(None),
    include_unavailable: bool = Query(False),
    include_unapproved: bool = Query(False),
    db: Session = Depends(get_db),
):
    query = db.query(Product, Shop).join(Shop, Product.shop_id == Shop.id)
    if not include_unapproved:
        query = query.filter(Shop.approval_status == "APPROVED")
    if shop_id is not None:
        query = query.filter(Product.shop_id == shop_id)
    if category and category != "All":
        query = query.filter(Product.category == category)
    if locality and locality != "All":
        query = query.filter(Shop.locality == locality)
    if not include_unavailable:
        query = query.filter(Product.is_available.is_(True))
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        query = query.filter(Product.name.ilike(pattern) | Product.category.ilike(pattern) | Shop.name.ilike(pattern))
    rows = query.order_by(Shop.eta_mins.asc(), Product.id.desc()).all()
    return [product_to_out(p, s) for p, s in rows]


@router.post("/shops/{shop_id}/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def add_product(shop_id: int, payload: ProductCreate, db: Session = Depends(get_db)):
    shop = db.query(Shop).filter(Shop.id == shop_id).first()
    if not shop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")
    mrp = payload.mrp_paise if payload.mrp_paise and payload.mrp_paise >= payload.price_paise else payload.price_paise
    product = Product(
        shop_id=shop.id,
        name=payload.name.strip(),
        category=payload.category.strip(),
        unit_label=payload.unit_label.strip(),
        price_paise=payload.price_paise,
        mrp_paise=mrp,
        stock_qty=payload.stock_qty,
        is_available=payload.is_available,
        emoji=payload.emoji.strip() or "🛍️",
        image_url=payload.image_url,
        description=payload.description,
    )
    db.add(product)
    db.commit()
    db.refresh(product)
    return product_to_out(product, shop)


@router.post("/shops/{shop_id}/products/bulk", response_model=List[ProductOut], status_code=status.HTTP_201_CREATED)
def bulk_add_products(shop_id: int, payload: BulkProductsRequest, db: Session = Depends(get_db)):
    shop = db.query(Shop).filter(Shop.id == shop_id).first()
    if not shop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")
    parsed = parse_bulk_products(payload.text, payload.default_category)
    if not parsed:
        raise HTTPException(status_code=422, detail="Could not parse any products. Use lines like 'Amul Milk 500ml - 28'.")
    created: List[Product] = []
    for item in parsed:
        p = Product(
            shop_id=shop.id,
            name=item.name,
            category=payload.default_category,
            unit_label=item.unit_label,
            price_paise=item.price_paise,
            mrp_paise=item.mrp_paise,
            stock_qty=item.stock_qty,
            is_available=True,
            emoji=item.emoji,
        )
        db.add(p)
        created.append(p)
    db.commit()
    for p in created:
        db.refresh(p)
    return [product_to_out(p, shop) for p in created]


@router.patch("/products/{product_id}", response_model=ProductOut)
def update_product(product_id: int, payload: ProductPatch, db: Session = Depends(get_db)):
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(product, k, v)
    if product.mrp_paise < product.price_paise:
        product.mrp_paise = product.price_paise
    db.commit()
    db.refresh(product)
    shop = db.query(Shop).filter(Shop.id == product.shop_id).one()
    return product_to_out(product, shop)


@router.delete("/products/{product_id}")
def delete_product(product_id: int, db: Session = Depends(get_db)):
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    db.delete(product)
    db.commit()
    return {"deleted": True, "id": product_id}
