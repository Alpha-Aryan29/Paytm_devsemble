from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class ShopCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    owner_name: str = Field(min_length=2, max_length=150)
    phone: str = Field(min_length=6, max_length=20)
    locality: str = Field(min_length=2, max_length=150)
    address: str = Field(min_length=3, max_length=300)
    category: str = Field(min_length=2, max_length=100)
    eta_mins: int = Field(default=12, ge=5, le=90)
    paytm_upi_id: str = Field(min_length=3, max_length=150)
    mitra_merchant_id: Optional[int] = None
    mitra_campaign_slug: Optional[str] = None
    badge_text: Optional[str] = None


class ShopPatch(BaseModel):
    is_open: Optional[bool] = None
    eta_mins: Optional[int] = Field(default=None, ge=5, le=90)
    mitra_merchant_id: Optional[int] = None
    mitra_campaign_slug: Optional[str] = None
    locality: Optional[str] = None


class AdminShopPatch(ShopPatch):
    approval_status: Optional[str] = Field(default=None, pattern="^(APPROVED|PENDING|SUSPENDED)$")
    is_featured: Optional[bool] = None


class ShopOut(BaseModel):
    id: int
    name: str
    slug: str
    owner_name: str
    phone: str
    locality: str
    address: str
    category: str
    eta_mins: int
    paytm_upi_id: str
    mitra_merchant_id: Optional[int] = None
    mitra_campaign_slug: Optional[str] = None
    is_open: bool
    approval_status: str = "APPROVED"
    is_featured: bool = False
    rating_tenths: int
    badge_text: Optional[str] = None
    product_count: int = 0
    order_count: int = 0
    revenue_paise: int = 0
    created_at: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class ProductCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    category: str = Field(min_length=2, max_length=100)
    unit_label: str = Field(default="1 unit", min_length=1, max_length=60)
    price_paise: int = Field(gt=0)
    mrp_paise: Optional[int] = Field(default=None, gt=0)
    stock_qty: int = Field(default=20, ge=0, le=10000)
    is_available: bool = True
    emoji: str = Field(default="🛍️", max_length=16)
    image_url: Optional[str] = None
    description: Optional[str] = None


class ProductPatch(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    category: Optional[str] = None
    unit_label: Optional[str] = None
    price_paise: Optional[int] = Field(default=None, gt=0)
    mrp_paise: Optional[int] = Field(default=None, gt=0)
    stock_qty: Optional[int] = Field(default=None, ge=0, le=10000)
    is_available: Optional[bool] = None
    emoji: Optional[str] = None
    image_url: Optional[str] = None
    description: Optional[str] = None


class BulkProductsRequest(BaseModel):
    text: str = Field(min_length=2, max_length=20_000)
    default_category: str = "Groceries"


class ProductOut(BaseModel):
    id: int
    shop_id: int
    shop_name: Optional[str] = None
    shop_locality: Optional[str] = None
    shop_eta_mins: Optional[int] = None
    shop_is_open: Optional[bool] = None
    name: str
    category: str
    unit_label: str
    price_paise: int
    mrp_paise: int
    stock_qty: int
    is_available: bool
    emoji: str
    image_url: Optional[str] = None
    description: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class OrderItemIn(BaseModel):
    product_id: int
    qty: int = Field(ge=1, le=50)


class OrderCreate(BaseModel):
    shop_id: int
    customer_name: str = Field(min_length=1, max_length=150)
    customer_phone: str = Field(min_length=6, max_length=20)
    locality: str = Field(min_length=2, max_length=150)
    delivery_address: str = Field(min_length=3, max_length=300)
    items: List[OrderItemIn] = Field(min_length=1, max_length=50)
    idempotency_key: str = Field(min_length=1, max_length=200)


class OrderPayRequest(BaseModel):
    event_id: str = Field(min_length=1, max_length=120)


class OrderStatusPatch(BaseModel):
    order_status: str = Field(pattern="^(PLACED|CONFIRMED|PACKING|OUT_FOR_DELIVERY|DELIVERED|CANCELLED)$")


class OrderOut(BaseModel):
    id: int
    order_code: str
    shop_id: int
    shop_name: str
    shop_eta_mins: int
    customer_name: str
    customer_phone: str
    locality: str
    delivery_address: str
    items_json: list
    subtotal_paise: int
    delivery_fee_paise: int
    total_paise: int
    payment_status: str
    order_status: str
    upi_uri: Optional[str] = None
    payment_mode: str = "MOCK"
    created_at: Optional[str] = None
    paid_at: Optional[str] = None


class DemandRequestIn(BaseModel):
    query_text: str = Field(min_length=2, max_length=400)
    locality: str = Field(default="Lodha Heaven · Phase 1", max_length=150)
    customer_name: str = Field(default="Lodha Heaven Resident", max_length=150)
    mitra_merchant_id: int = 1


class DemandRequestOut(BaseModel):
    id: int
    query_text: str
    locality: str
    customer_name: str
    synced_to_mitra: bool
    mitra_merchant_id: Optional[int] = None
    sync_note: Optional[str] = None
    created_at: Optional[str] = None
