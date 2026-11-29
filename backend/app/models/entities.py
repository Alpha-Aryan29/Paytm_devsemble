import hashlib
import os
from sqlalchemy import Column, Integer, String, DateTime, JSON, ForeignKey, Boolean, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base


def hash_password(password: str) -> str:
    """PBKDF2-SHA256 with a random per-user salt (app/security.py)."""
    from app.security import hash_password as _hash
    return _hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Constant-time check; also accepts hashes from the earlier fixed-salt scheme."""
    from app.security import verify_password as _verify
    return _verify(plain_password, hashed_password)


class Merchant(Base):
    __tablename__ = "merchants"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    
    # Merchant operational attributes
    # Capabilities list: ["printer", "design_skill", "sublimation", etc.]
    capabilities = Column(JSON, default=list, nullable=False)
    capacity_per_day = Column(Integer, default=50, nullable=False)  # shirts/day-equivalent
    
    # Financial attributes - ALWAYS integer paise
    budget_paise = Column(Integer, default=2000000, nullable=False)  # e.g. ₹20,000 = 2,000,000 paise

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    opportunities = relationship("Opportunity", back_populates="merchant", cascade="all, delete-orphan")
    campaigns = relationship("Campaign", back_populates="merchant", cascade="all, delete-orphan")
    reservations = relationship("Reservation", back_populates="merchant", cascade="all, delete-orphan")
    payment_events = relationship("PaymentEvent", back_populates="merchant", cascade="all, delete-orphan")


class DemandSignal(Base):
    __tablename__ = "demand_signals"

    id = Column(Integer, primary_key=True, index=True)
    merchant_id = Column(Integer, ForeignKey("merchants.id"), nullable=True, index=True)
    source = Column(String(100), default="synthetic", nullable=False)
    raw_text = Column(Text, nullable=False)
    category = Column(String(100), nullable=True)  # e.g. "t_shirt", "hoodie", "mug", "noise"
    detected_quantity = Column(Integer, nullable=True)
    target_date = Column(String(100), nullable=True)
    # sha256(merchant id + normalized sender) from chat imports; never the name or number itself
    sender_hash = Column(String(64), nullable=True, index=True)
    intent_score = Column(Integer, default=0, nullable=False)  # 0 to 100
    status = Column(String(50), default="RAW", nullable=False)  # RAW, PROCESSED, CLUSTERED
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class Opportunity(Base):
    __tablename__ = "opportunities"

    id = Column(Integer, primary_key=True, index=True)
    merchant_id = Column(Integer, ForeignKey("merchants.id"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    demand_summary = Column(Text, nullable=True)
    product_category = Column(String(100), nullable=False)
    estimated_units = Column(Integer, default=0, nullable=False)
    
    # Evidence IDs list [1, 2, 4] from DemandSignal.id - satisfying Rule #3
    evidence_signal_ids = Column(JSON, default=list, nullable=False)
    confidence_score = Column(Integer, default=0, nullable=False)  # 0 to 100
    status = Column(String(50), default="IDENTIFIED", nullable=False)  # IDENTIFIED, CAMPAIGN_CREATED, DISMISSED

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    merchant = relationship("Merchant", back_populates="opportunities")
    campaigns = relationship("Campaign", back_populates="opportunity")


class Campaign(Base):
    __tablename__ = "campaigns"

    id = Column(Integer, primary_key=True, index=True)
    merchant_id = Column(Integer, ForeignKey("merchants.id"), nullable=False, index=True)
    opportunity_id = Column(Integer, ForeignKey("opportunities.id"), nullable=True, index=True)
    
    title = Column(String(255), nullable=False)
    slug = Column(String(255), unique=True, index=True, nullable=False)
    description = Column(Text, nullable=True)
    sku = Column(String(100), nullable=True)
    marketing_copy = Column(Text, nullable=True)
    terms = Column(Text, nullable=True)
    # Hindi copy translated ONCE (at publish) and stored: {title, item_name, description, marketing_copy, terms}.
    # Prices are never taken from here; the storefront renders them from the paise fields.
    copy_hi = Column(JSON, nullable=True)
    copy_hi_source = Column(String(20), nullable=True)  # "ai" | "template" | "stored"
    version = Column(Integer, default=1, nullable=False)
    state = Column(String(50), default="DRAFT", nullable=False)  # DRAFT, PROPOSED, APPROVED, ACTIVE, PAUSED, COMPLETED

    item_name = Column(String(255), nullable=False)
    
    # All money in integer paise (Rule #1)
    base_price_paise = Column(Integer, nullable=False)     # Standard catalog price
    target_price_paise = Column(Integer, nullable=False)   # Offer price to buyers
    cost_price_paise = Column(Integer, nullable=False)     # Merchant variable cost (Strictly hidden from public endpoints - Rule #4)
    fixed_cost_paise = Column(Integer, default=0, nullable=False) # Fixed campaign overhead in paise
    voucher_deposit_paise = Column(Integer, default=0, nullable=False)  # Deposit paid to reserve voucher
    voucher_discount_paise = Column(Integer, default=0, nullable=False) # Discount face value

    min_units = Column(Integer, default=1, nullable=False)
    max_units = Column(Integer, default=50, nullable=False)
    reserved_units = Column(Integer, default=0, nullable=False)
    production_days = Column(Integer, default=1, nullable=False)

    costs_verified = Column(Boolean, default=False, nullable=False)
    # Accepted demo working capital (engine/working_capital.py); added to the merchant budget in the cash gate.
    approved_credit_paise = Column(Integer, default=0, server_default="0", nullable=False)
    approved_version = Column(Integer, nullable=True)

    starts_at = Column(DateTime(timezone=True), nullable=True)
    ends_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    merchant = relationship("Merchant", back_populates="campaigns")
    opportunity = relationship("Opportunity", back_populates="campaigns")
    launch_plan = relationship("LaunchPlan", back_populates="campaign", uselist=False, cascade="all, delete-orphan")
    reservations = relationship("Reservation", back_populates="campaign", cascade="all, delete-orphan")


class LaunchPlan(Base):
    __tablename__ = "launch_plans"

    id = Column(Integer, primary_key=True, index=True)
    campaign_id = Column(Integer, ForeignKey("campaigns.id"), unique=True, nullable=False, index=True)
    merchant_id = Column(Integer, ForeignKey("merchants.id"), nullable=False, index=True)
    
    # Computed by deterministic engine in engine/ (Rule #2)
    readiness_score = Column(Integer, nullable=False)  # 0 to 100
    break_even_units = Column(Integer, nullable=False)
    projected_margin_paise = Column(Integer, nullable=False)
    max_loss_paise = Column(Integer, nullable=False)
    
    # Cost & capacity snapshot taken at launch time
    unit_cost_paise_snapshot = Column(Integer, nullable=True)
    capacity_snapshot = Column(Integer, nullable=True)  # merchant capacity PER DAY at launch
    
    is_approved = Column(Boolean, default=False, nullable=False)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    
    channel_plan = Column(JSON, default=dict, nullable=True)
    contingency_notes = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    campaign = relationship("Campaign", back_populates="launch_plan")


class Reservation(Base):
    __tablename__ = "reservations"

    id = Column(Integer, primary_key=True, index=True)
    campaign_id = Column(Integer, ForeignKey("campaigns.id"), nullable=False, index=True)
    merchant_id = Column(Integer, ForeignKey("merchants.id"), nullable=False, index=True)
    
    customer_name = Column(String(255), nullable=False)
    customer_phone = Column(String(50), nullable=False)
    customer_email = Column(String(255), nullable=True)
    
    units_reserved = Column(Integer, default=1, nullable=False)
    # Advance token due for this reservation (paid once status is CONFIRMED). Integer paise (Rule #1)
    deposit_paid_paise = Column(Integer, nullable=False)
    # Size breakdown, e.g. {"M": 2}; sums to units_reserved. Drives the supplier blank-stock order.
    sizes = Column(JSON, nullable=True)
    # Group orders: [{"name": "Aman", "size": "L"}, ...] (one entry per unit)
    line_items = Column(JSON, nullable=True)
    paid_at = Column(DateTime(timezone=True), nullable=True)
    refunded_at = Column(DateTime(timezone=True), nullable=True)  # set when the deadline refund ran

    # Idempotency and uniqueness guarantees (Rule #6)
    idempotency_key = Column(String(255), unique=True, index=True, nullable=False)
    voucher_code = Column(String(100), unique=True, index=True, nullable=False)
    consent_at = Column(DateTime(timezone=True), nullable=True)
    
    # PENDING_PAYMENT (spots held, token unpaid), CONFIRMED (token paid; counts toward demand),
    # CANCELLED, REDEEMED, REFUNDED (token returned at the deadline). Only CONFIRMED/REDEEMED count in the launch gate.
    status = Column(String(50), default="PENDING_PAYMENT", nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    campaign = relationship("Campaign", back_populates="reservations")
    merchant = relationship("Merchant", back_populates="reservations")
    payment_events = relationship("PaymentEvent", back_populates="reservation")


class WorkingCapitalFacility(Base):
    """An accepted demo working-capital advance (never a real loan; no lending API is called)."""
    __tablename__ = "working_capital_facilities"

    id = Column(Integer, primary_key=True, index=True)
    # "wc:<campaign id>:<credit before>" -> two concurrent accepts of the same offer cannot both land
    facility_key = Column(String(100), unique=True, index=True, nullable=False)
    campaign_id = Column(Integer, ForeignKey("campaigns.id"), nullable=False, index=True)
    merchant_id = Column(Integer, ForeignKey("merchants.id"), nullable=False, index=True)
    amount_paise = Column(Integer, nullable=False)
    pipeline_paise = Column(Integer, nullable=False)
    status = Column(String(30), default="ACCEPTED", nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class SupplierQuote(Base):
    """A supplier's rate for a launched batch (simulated in the demo) and the merchant's decision."""
    __tablename__ = "supplier_quotes"

    id = Column(Integer, primary_key=True, index=True)
    campaign_id = Column(Integer, ForeignKey("campaigns.id"), nullable=False, index=True)
    merchant_id = Column(Integer, ForeignKey("merchants.id"), nullable=False, index=True)
    supplier_name = Column(String(255), nullable=False)
    units = Column(Integer, nullable=False)
    unit_quote_paise = Column(Integer, nullable=False)
    quote_total_paise = Column(Integer, nullable=False)
    profit_paise = Column(Integer, nullable=False)
    planned_profit_paise = Column(Integer, nullable=False)
    status = Column(String(20), default="PENDING", nullable=False)  # PENDING, APPROVED, REJECTED
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    decided_at = Column(DateTime(timezone=True), nullable=True)


class PaymentEvent(Base):
    __tablename__ = "payment_events"

    id = Column(Integer, primary_key=True, index=True)
    # Unique event ID guarantee (Rule #7)
    event_id = Column(String(255), unique=True, index=True, nullable=False)
    reservation_id = Column(Integer, ForeignKey("reservations.id"), nullable=True, index=True)
    merchant_id = Column(Integer, ForeignKey("merchants.id"), nullable=False, index=True)
    
    amount_paise = Column(Integer, nullable=False)  # Integer paise (Rule #1)
    currency = Column(String(10), default="INR", nullable=False)
    status = Column(String(50), nullable=False)  # SUCCESS, FAILED, PENDING, REFUNDED
    payment_method = Column(String(50), default="UPI", nullable=False)
    mock_provider_ref = Column(String(255), nullable=True)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    merchant = relationship("Merchant", back_populates="payment_events")
    reservation = relationship("Reservation", back_populates="payment_events")
