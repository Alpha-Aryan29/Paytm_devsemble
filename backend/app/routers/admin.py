"""Super Admin endpoints: manage all registered shops, products, orders, and Mitra sync."""

import os
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import DemandRequest, Order, Product, Shop
from app.routers.orders import _order_out
from app.routers.shops import product_to_out, shop_to_out
from app.schemas import AdminShopPatch, DemandRequestOut, OrderOut, ProductOut, ShopOut
from app.services.mitra_sync import fetch_mitra_status, push_demand_to_mitra

router = APIRouter(prefix="/api/admin", tags=["Super Admin"])

ADMIN_EMAIL = os.environ.get("SUPER_ADMIN_EMAIL", "admin@mitralocal.in")
ADMIN_PASSWORD = os.environ.get("SUPER_ADMIN_PASSWORD", "admin123")
ADMIN_KEY = os.environ.get("SUPER_ADMIN_TOKEN", "mitra_super_admin_token")


class AdminLoginIn(BaseModel):
    email: str
    password: str


def require_super_admin(x_admin_key: Optional[str] = Header(None, alias="X-Admin-Key")) -> str:
    if x_admin_key != ADMIN_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Super Admin access required (X-Admin-Key header).",
        )
    return x_admin_key


@router.post("/login")
def admin_login(payload: AdminLoginIn):
    if payload.email.strip().lower() != ADMIN_EMAIL.lower() or payload.password != ADMIN_PASSWORD:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid super admin credentials.")
    return {
        "token": ADMIN_KEY,
        "admin": {"name": "Super Admin", "email": ADMIN_EMAIL, "role": "SUPER_ADMIN"},
    }


@router.get("/overview")
def admin_overview(
    _: str = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    shops = db.query(Shop).all()
    products = db.query(Product).all()
    orders = db.query(Order).all()
    paid_orders = [o for o in orders if o.payment_status == "PAID"]
    gmv_paise = sum(o.total_paise for o in paid_orders)
    demand_total = db.query(DemandRequest).count()
    demand_synced = db.query(DemandRequest).filter(DemandRequest.synced_to_mitra.is_(True)).count()

    return {
        "shops": {
            "total": len(shops),
            "approved": sum(1 for s in shops if s.approval_status == "APPROVED"),
            "pending": sum(1 for s in shops if s.approval_status == "PENDING"),
            "suspended": sum(1 for s in shops if s.approval_status == "SUSPENDED"),
            "open_now": sum(1 for s in shops if s.is_open and s.approval_status == "APPROVED"),
            "mitra_linked": sum(1 for s in shops if s.mitra_merchant_id is not None),
        },
        "products": {
            "total": len(products),
            "available": sum(1 for p in products if p.is_available and p.stock_qty > 0),
            "out_of_stock": sum(1 for p in products if p.stock_qty <= 0),
        },
        "orders": {
            "total": len(orders),
            "paid": len(paid_orders),
            "delivered": sum(1 for o in orders if o.order_status == "DELIVERED"),
            "gmv_paise": int(gmv_paise),
        },
        "demand": {
            "total": demand_total,
            "synced_to_mitra": demand_synced,
        },
        "mitra": fetch_mitra_status(),
    }


@router.get("/shops", response_model=List[ShopOut])
def admin_list_all_shops(
    locality: Optional[str] = Query(None),
    approval_status: Optional[str] = Query(None),
    _: str = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    q = db.query(Shop)
    if locality and locality != "All":
        q = q.filter(Shop.locality == locality)
    if approval_status and approval_status != "All":
        q = q.filter(Shop.approval_status == approval_status)
    shops = q.order_by(Shop.id.desc()).all()
    return [shop_to_out(s, db) for s in shops]


@router.patch("/shops/{shop_id}", response_model=ShopOut)
def admin_update_shop(
    shop_id: int,
    payload: AdminShopPatch,
    _: str = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    shop = db.query(Shop).filter(Shop.id == shop_id).first()
    if not shop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(shop, field, val)
    db.commit()
    db.refresh(shop)
    return shop_to_out(shop, db)


@router.delete("/shops/{shop_id}")
def admin_delete_shop(
    shop_id: int,
    _: str = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    shop = db.query(Shop).filter(Shop.id == shop_id).first()
    if not shop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shop not found.")
    db.delete(shop)
    db.commit()
    return {"deleted": True, "id": shop_id}


@router.get("/products", response_model=List[ProductOut])
def admin_list_all_products(
    shop_id: Optional[int] = Query(None),
    _: str = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    q = db.query(Product, Shop).join(Shop, Product.shop_id == Shop.id)
    if shop_id is not None:
        q = q.filter(Product.shop_id == shop_id)
    rows = q.order_by(Product.id.desc()).limit(200).all()
    return [product_to_out(p, s) for p, s in rows]


@router.patch("/products/{product_id}", response_model=ProductOut)
def admin_update_product(
    product_id: int,
    payload: ProductPatch,
    _: str = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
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
def admin_delete_product(
    product_id: int,
    _: str = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")
    db.delete(product)
    db.commit()
    return {"deleted": True, "id": product_id}


@router.get("/orders", response_model=List[OrderOut])
def admin_list_all_orders(
    shop_id: Optional[int] = Query(None),
    _: str = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    q = db.query(Order, Shop).join(Shop, Order.shop_id == Shop.id)
    if shop_id is not None:
        q = q.filter(Order.shop_id == shop_id)
    rows = q.order_by(Order.id.desc()).limit(100).all()
    return [_order_out(o, s) for o, s in rows]


@router.get("/demand-requests", response_model=List[DemandRequestOut])
def admin_list_demand(
    _: str = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    rows = db.query(DemandRequest).order_by(DemandRequest.id.desc()).limit(50).all()
    return [
        DemandRequestOut(
            id=r.id,
            query_text=r.query_text,
            locality=r.locality,
            customer_name=r.customer_name,
            synced_to_mitra=r.synced_to_mitra,
            mitra_merchant_id=r.mitra_merchant_id,
            sync_note=r.sync_note,
            created_at=r.created_at.isoformat() if r.created_at else None,
        )
        for r in rows
    ]


@router.post("/demand-requests/sync-queued")
def admin_sync_queued_demand(
    _: str = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    pending = db.query(DemandRequest).filter(DemandRequest.synced_to_mitra.is_(False)).all()
    synced = 0
    for req in pending:
        ok, note = push_demand_to_mitra(
            req.query_text,
            req.locality,
            req.customer_name,
            merchant_id=req.mitra_merchant_id or 1,
        )
        req.synced_to_mitra = ok
        req.sync_note = note
        if ok:
            synced += 1
    db.commit()
    return {"checked": len(pending), "synced": synced}
