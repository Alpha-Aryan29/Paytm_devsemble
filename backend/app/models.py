from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class Shop(Base):
    __tablename__ = "shops"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    slug = Column(String(200), unique=True, index=True, nullable=False)
    owner_name = Column(String(150), nullable=False)
    phone = Column(String(20), nullable=False)
    locality = Column(String(150), nullable=False, index=True)
    address = Column(String(300), nullable=False)
    category = Column(String(100), nullable=False, index=True)
    eta_mins = Column(Integer, default=12, nullable=False)
    paytm_upi_id = Column(String(150), nullable=False)
    mitra_merchant_id = Column(Integer, nullable=True, index=True)
    mitra_campaign_slug = Column(String(200), nullable=True)
    is_open = Column(Boolean, default=True, nullable=False)
    # Super Admin moderation & featuring (server_default for ensure_schema compatibility)
    approval_status = Column(String(30), default="APPROVED", server_default="'APPROVED'", nullable=False)
    is_featured = Column(Boolean, default=False, server_default="0", nullable=False)
    rating_tenths = Column(Integer, default=48, nullable=False)  # 48 = 4.8 stars (no floats)
    badge_text = Column(String(80), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    products = relationship("Product", back_populates="shop", cascade="all, delete-orphan")
    orders = relationship("Order", back_populates="shop", cascade="all, delete-orphan")


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    shop_id = Column(Integer, ForeignKey("shops.id"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    category = Column(String(100), nullable=False, index=True)
    unit_label = Column(String(60), default="1 unit", nullable=False)
    # All money strictly integer paise (1 INR = 100 paise)
    price_paise = Column(Integer, nullable=False)
    mrp_paise = Column(Integer, nullable=False)
    stock_qty = Column(Integer, default=20, nullable=False)
    is_available = Column(Boolean, default=True, nullable=False)
    emoji = Column(String(16), default="🛍️", nullable=False)
    image_url = Column(Text, nullable=True)
    description = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    shop = relationship("Shop", back_populates="products")


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    order_code = Column(String(40), unique=True, index=True, nullable=False)
    shop_id = Column(Integer, ForeignKey("shops.id"), nullable=False, index=True)
    customer_name = Column(String(150), nullable=False)
    customer_phone = Column(String(20), nullable=False)
    locality = Column(String(150), nullable=False)
    delivery_address = Column(String(300), nullable=False)
    items_json = Column(JSON, nullable=False)

    # Integer paise totals
    subtotal_paise = Column(Integer, nullable=False)
    delivery_fee_paise = Column(Integer, default=0, nullable=False)
    total_paise = Column(Integer, nullable=False)

    payment_status = Column(String(30), default="PENDING", nullable=False)  # PENDING | PAID
    order_status = Column(String(30), default="PLACED", nullable=False)  # PLACED | CONFIRMED | PACKING | OUT_FOR_DELIVERY | DELIVERED | CANCELLED
    idempotency_key = Column(String(200), unique=True, index=True, nullable=False)
    mock_upi_ref = Column(String(120), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    paid_at = Column(DateTime(timezone=True), nullable=True)

    shop = relationship("Shop", back_populates="orders")


class DemandRequest(Base):
    __tablename__ = "demand_requests"

    id = Column(Integer, primary_key=True, index=True)
    query_text = Column(String(400), nullable=False)
    locality = Column(String(150), nullable=False)
    customer_name = Column(String(150), default="Lodha Heaven Resident", nullable=False)
    synced_to_mitra = Column(Boolean, default=False, nullable=False)
    mitra_merchant_id = Column(Integer, nullable=True)
    sync_note = Column(String(300), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
