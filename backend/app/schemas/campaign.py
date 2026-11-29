from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# Merchant Request / Response Schemas
# ---------------------------------------------------------------------------

class CreateCampaignRequest(BaseModel):
    merchant_id: int
    opportunity_id: Optional[int] = None
    title: str
    item_name: str
    target_price_paise: int = Field(gt=0, description="Offer price to buyer in integer paise")
    cost_price_paise: int = Field(gt=0, description="Merchant variable cost in integer paise (Rule #1)")
    base_price_paise: Optional[int] = Field(default=None, description="Catalog/MRP price in paise")
    fixed_cost_paise: Optional[int] = Field(default=0, ge=0, description="Fixed overhead cost in paise")
    voucher_deposit_paise: Optional[int] = Field(default=5000, ge=0, description="Deposit required to reserve voucher (e.g. ₹50 = 5000 paise)")
    voucher_discount_paise: Optional[int] = Field(default=0, ge=0)
    min_units: Optional[int] = Field(default=18, ge=1)
    max_units: Optional[int] = Field(default=50, ge=1)
    production_days: Optional[int] = Field(default=1, ge=1)
    costs_verified: Optional[bool] = Field(default=True)
    description: Optional[str] = None
    sku: Optional[str] = None
    marketing_copy: Optional[str] = None
    terms: Optional[str] = None
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None


class CampaignResponse(BaseModel):
    id: int
    merchant_id: int
    opportunity_id: Optional[int] = None
    title: str
    slug: str
    description: Optional[str] = None
    sku: Optional[str] = None
    marketing_copy: Optional[str] = None
    terms: Optional[str] = None
    item_name: str
    version: int
    state: str
    base_price_paise: int
    target_price_paise: int
    cost_price_paise: int
    fixed_cost_paise: int
    voucher_deposit_paise: int
    voucher_discount_paise: int
    min_units: int
    max_units: int
    reserved_units: int
    production_days: int
    costs_verified: bool
    approved_version: Optional[int] = None
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class ReadinessResponse(BaseModel):
    campaign_id: int
    state: str
    version: int
    is_ready: bool
    readiness_score: int
    break_even_units: int
    buffered_target_units: int
    confirmed_units: int
    capacity_units: int
    required_cash_paise: int
    merchant_budget_paise: int
    unit_contribution_paise: int
    projected_margin_paise: int
    gates: Dict[str, Any]


class LaunchPlanResponse(BaseModel):
    id: int
    campaign_id: int
    merchant_id: int
    readiness_score: int
    break_even_units: int
    projected_margin_paise: int
    max_loss_paise: int
    unit_cost_paise_snapshot: Optional[int] = None
    capacity_snapshot: Optional[int] = None
    is_approved: bool
    approved_at: Optional[datetime] = None
    channel_plan: Optional[Dict[str, Any]] = None
    contingency_notes: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class LaunchCampaignResponse(BaseModel):
    campaign: CampaignResponse
    launch_plan: LaunchPlanResponse
    message: str


# ---------------------------------------------------------------------------
# Public Storefront Schemas (Strictly No Costs, Margins, or Customer Lists)
# ---------------------------------------------------------------------------

class PublicCampaignResponse(BaseModel):
    """Hard Rule #4: Public storefront endpoints must never expose costs, margins, or customer lists."""
    title: str
    slug: str
    item_name: str
    description: Optional[str] = None
    marketing_copy: Optional[str] = None
    terms: Optional[str] = None
    target_price_paise: int  # Price buyer pays in paise
    base_price_paise: int    # Standard catalog price
    voucher_deposit_paise: int  # Reservation deposit
    voucher_discount_paise: int
    total_spots: int
    spots_left: int
    state: str
    ends_at: Optional[datetime] = None
    is_active: bool


class CreateReservationRequest(BaseModel):
    customer_name: str
    customer_phone: str
    customer_email: Optional[str] = None
    units: int = Field(default=1, ge=1, le=10, description="Units to reserve")
    idempotency_key: str = Field(description="Unique client idempotency token")
    consent: bool = Field(description="Customer consent confirmation")


class PublicReservationResponse(BaseModel):
    reservation_id: int
    voucher_code: str
    customer_name: str
    units_reserved: int
    deposit_paid_paise: int
    status: str
    idempotency_key: str
    consent_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    message: str
