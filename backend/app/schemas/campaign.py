from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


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
    copy_hi: Optional[Dict[str, Optional[str]]] = None
    copy_hi_source: Optional[str] = None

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
    pending_units: int = 0
    gates: Dict[str, Any]
    credit_paise: int = 0
    # Present only when the cash gate fails and FEATURE_WORKING_CAPITAL is on
    loan_offer: Optional["LoanOfferResponse"] = None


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
    merchant_name: Optional[str] = None
    copy_hi: Optional[Dict[str, Optional[str]]] = None
    guarantee: Optional["RefundGuarantee"] = None


SIZES = ("S", "M", "L", "XL", "XXL")
MAX_GROUP_ITEMS = 100


class LineItem(BaseModel):
    """One unit in a group order (e.g. a class rep ordering for classmates)."""
    name: str = Field(min_length=1, max_length=80)
    size: str

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name is required for each row.")
        return v

    @field_validator("size")
    @classmethod
    def _valid_size(cls, v: str) -> str:
        v = v.strip().upper()
        if v not in SIZES:
            raise ValueError(f"Size must be one of {', '.join(SIZES)}.")
        return v


class CreateReservationRequest(BaseModel):
    customer_name: str = Field(min_length=1, max_length=120)
    customer_phone: str = Field(min_length=1, max_length=20)
    customer_email: Optional[str] = None
    units: int = Field(default=1, ge=1, le=10, description="Units to reserve (single order)")
    size: Optional[str] = Field(default=None, description="Size for a single order (S..XXL)")
    items: Optional[List[LineItem]] = Field(
        default=None,
        max_length=MAX_GROUP_ITEMS,
        description="Group order: one row per unit. When present, units = len(items).",
    )
    idempotency_key: str = Field(min_length=1, max_length=255, description="Unique client idempotency token")
    consent: bool = Field(description="Customer consent confirmation")

    @field_validator("size")
    @classmethod
    def _valid_size(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        v = v.strip().upper()
        if v not in SIZES:
            raise ValueError(f"Size must be one of {', '.join(SIZES)}.")
        return v

    @property
    def is_group(self) -> bool:
        return bool(self.items)

    @property
    def total_units(self) -> int:
        return len(self.items) if self.items else self.units

    def size_breakdown(self) -> Optional[Dict[str, int]]:
        if self.items:
            counts: Dict[str, int] = {}
            for it in self.items:
                counts[it.size] = counts.get(it.size, 0) + 1
            return {s: counts[s] for s in SIZES if s in counts}
        return {self.size: self.units} if self.size else None


class PayReservationRequest(BaseModel):
    event_id: str = Field(min_length=1, max_length=255, description="Client-generated unique payment event id")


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
    sizes: Optional[Dict[str, int]] = None
    is_paid: bool = False
    # Demo-only UPI intent for the mock QR. Never a real payee.
    upi_uri: Optional[str] = None
    payment_mode: str = "MOCK"


class ProductionTaskOut(BaseModel):
    task_type: str
    label: str
    start_date: str
    end_date: str
    units: int
    batch_number: Optional[int] = None
    details: str = ""


class SupplierOrderOut(BaseModel):
    item_name: str
    total_units: int
    sizes: Dict[str, int]
    unsized_units: int
    needed_by: str
    message: str
    message_source: str          # "template" | "ai"
    whatsapp_url: str


class ProductionPlanResponse(BaseModel):
    campaign_id: int
    state: str
    paid_units: int
    capacity_per_day: int
    total_batches: int
    start_date: str
    end_date: str
    tasks: List[ProductionTaskOut]
    total_material_cost_paise: int
    supplier: Optional[SupplierOrderOut] = None
    report: Dict[str, int]


class ShareMessage(BaseModel):
    lang: str
    text: str
    whatsapp_url: str


class ShareKitResponse(BaseModel):
    campaign_id: int
    storefront_url: str
    messages: List[ShareMessage]
    title: str
    item_name: str
    merchant_name: str
    price_paise: int
    token_paise: int
    spots_left: int
    ends_at: Optional[datetime] = None


class EvaluateExpiryRequest(BaseModel):
    merchant_id: Optional[int] = None
    # Demo only (ENV=MOCK): treat the booking deadline as reached now.
    simulate_deadline: bool = False


class ExpiryResponse(BaseModel):
    campaign_id: int
    action: str  # REFUNDED | ALREADY_REFUNDED | NONE
    reason: str
    state: str
    refunded_reservations: int
    refunded_paise: int
    released_holds: int
    payments: str = "MOCK"


class RefundGuarantee(BaseModel):
    """Public trust badge. Counts only; never costs, margins or customer details (Hard Rule #4)."""
    target_units: int
    paid_units: int
    deadline: Optional[datetime] = None
    token_paise: int
    refunded: bool = False

class LoanOfferResponse(BaseModel):
    campaign_id: int
    eligible: bool
    amount_paise: int
    shortfall_paise: int
    pipeline_paise: int
    limit_paise: int
    credit_paise: int  # already accepted
    reason: str
    disclaimer: str
    payments: str = "MOCK"


class AcceptLoanRequest(BaseModel):
    merchant_id: Optional[int] = None
    amount_paise: int  # must equal the current offer (stale offers are rejected)

    @field_validator("amount_paise")
    @classmethod
    def _positive(cls, v):
        if v <= 0:
            raise ValueError("amount_paise must be positive")
        return v


class AcceptLoanResponse(BaseModel):
    campaign_id: int
    action: str  # ACCEPTED | ALREADY_ACCEPTED
    credit_paise: int
    facility_id: Optional[int] = None
    disclaimer: str
    payments: str = "MOCK"


class SupplierQuoteResponse(BaseModel):
    """Supplier quote + what the batch earns at that rate (engine/supplier_quote.py). Merchant-only."""
    id: int
    campaign_id: int
    supplier_name: str
    status: str  # PENDING | APPROVED | REJECTED
    units: int
    unit_quote_paise: int
    planned_unit_cost_paise: int
    quote_total_paise: int
    revenue_paise: int
    fixed_cost_paise: int
    profit_paise: int
    planned_profit_paise: int
    profit_change_paise: int
    margin_bps: int
    approvable: bool
    verdict: str
    created_at: Optional[datetime] = None
    decided_at: Optional[datetime] = None
    payments: str = "MOCK"


class SupplierQuoteDecision(BaseModel):
    merchant_id: Optional[int] = None
    approve: bool


PublicCampaignResponse.model_rebuild()
ReadinessResponse.model_rebuild()
