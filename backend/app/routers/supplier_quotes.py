"""Supplier quote notification (after launch): simulate the supplier's reply, then approve/reject it.

Numbers come from engine/supplier_quote.py. The supplier reply is a demo (ENV=MOCK only); no
message is sent and no money moves. Decisions are atomic (conditional UPDATE on status=PENDING).
"""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.auth import resolve_merchant_id
from app.config import settings
from app.database import get_db
from app.engine.production_plan import paid_units
from app.engine.supplier_quote import DEMO_SUPPLIER_NAME, demo_supplier_rate, evaluate_quote
from app.models.entities import Campaign, LaunchPlan, Reservation, SupplierQuote
from app.schemas.campaign import SupplierQuoteDecision, SupplierQuoteResponse

router = APIRouter(prefix="/api/campaigns", tags=["Supplier quotes"])

LAUNCHED = ("APPROVED", "IN_PRODUCTION", "FULFILLED")


def _launched_campaign(db: Session, campaign_id: int, merchant_id: int) -> Campaign:
    if not settings.FEATURE_SUPPLIER_QUOTE:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Supplier quotes are switched off.")
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found.")
    if campaign.merchant_id != merchant_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"Forbidden: You do not own campaign {campaign.id}.")
    plan = db.query(LaunchPlan).filter(LaunchPlan.campaign_id == campaign.id).first()
    if campaign.state not in LAUNCHED or not plan or not plan.is_approved:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Launch the campaign first; the supplier quotes after the order is placed.")
    return campaign


def _out(campaign: Campaign, q: SupplierQuote) -> SupplierQuoteResponse:
    e = evaluate_quote(
        units=q.units, price_paise=campaign.target_price_paise, unit_quote_paise=q.unit_quote_paise,
        planned_unit_cost_paise=campaign.cost_price_paise, fixed_cost_paise=campaign.fixed_cost_paise,
    )
    return SupplierQuoteResponse(
        id=q.id, campaign_id=campaign.id, supplier_name=q.supplier_name, status=q.status,
        created_at=q.created_at, decided_at=q.decided_at, **e.__dict__,
    )


def _latest(db: Session, campaign_id: int) -> Optional[SupplierQuote]:
    return (
        db.query(SupplierQuote).filter(SupplierQuote.campaign_id == campaign_id)
        .order_by(SupplierQuote.id.desc()).first()
    )


@router.get("/{campaign_id}/supplier-quote", response_model=Optional[SupplierQuoteResponse])
def get_supplier_quote(
    campaign_id: int,
    merchant_id: Optional[int] = Query(None),
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """Latest supplier quote for the batch, or null if none has arrived yet."""
    campaign = _launched_campaign(db, campaign_id, resolve_merchant_id(x_merchant_id, merchant_id))
    q = _latest(db, campaign.id)
    return _out(campaign, q) if q else None


@router.post("/{campaign_id}/supplier-quote/simulate", response_model=SupplierQuoteResponse)
def simulate_supplier_quote(
    campaign_id: int,
    merchant_id: Optional[int] = Query(None),
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """Demo (ENV=MOCK): the supplier replies to the order with a bulk rate.

    Idempotent while a quote is pending or approved: returns that quote instead of a new one.
    After a rejection it produces a fresh quote (the merchant asked for a better rate).
    """
    if settings.ENV.upper() != "MOCK":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Simulated supplier replies are demo-only (ENV=MOCK).")
    campaign = _launched_campaign(db, campaign_id, resolve_merchant_id(x_merchant_id, merchant_id))
    latest = _latest(db, campaign.id)
    if latest and latest.status in ("PENDING", "APPROVED"):
        return _out(campaign, latest)

    reservations = db.query(Reservation).filter(Reservation.campaign_id == campaign.id).all()
    units = paid_units(reservations)
    if units <= 0:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="No paid reservations to order stock for.")
    rate = demo_supplier_rate(units, campaign.cost_price_paise)
    if latest and latest.status == "REJECTED":
        # Re-quote after a rejection: the supplier drops another rupee (never below 1 rupee)
        rate = max(100, min(rate, latest.unit_quote_paise - 100))
    e = evaluate_quote(units=units, price_paise=campaign.target_price_paise, unit_quote_paise=rate,
                       planned_unit_cost_paise=campaign.cost_price_paise, fixed_cost_paise=campaign.fixed_cost_paise)
    q = SupplierQuote(
        campaign_id=campaign.id, merchant_id=campaign.merchant_id, supplier_name=DEMO_SUPPLIER_NAME,
        units=units, unit_quote_paise=rate, quote_total_paise=e.quote_total_paise,
        profit_paise=e.profit_paise, planned_profit_paise=e.planned_profit_paise, status="PENDING",
    )
    db.add(q)
    db.commit()
    db.refresh(q)
    return _out(campaign, q)


@router.post("/{campaign_id}/supplier-quote/{quote_id}/decision", response_model=SupplierQuoteResponse)
def decide_supplier_quote(
    campaign_id: int,
    quote_id: int,
    payload: SupplierQuoteDecision,
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """Approve or reject a pending quote. Approval is refused if the batch would lose money."""
    campaign = _launched_campaign(db, campaign_id, resolve_merchant_id(x_merchant_id, payload.merchant_id))
    q = db.query(SupplierQuote).filter(SupplierQuote.id == quote_id, SupplierQuote.campaign_id == campaign.id).first()
    if not q:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quote not found.")
    wanted = "APPROVED" if payload.approve else "REJECTED"
    if q.status == wanted:
        return _out(campaign, q)  # idempotent repeat (double click, retry)
    if q.status != "PENDING":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"This quote was already {q.status.lower()}.")
    if payload.approve and not _out(campaign, q).approvable:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="At this rate the batch loses money; reject it and ask for a better rate.")

    res = db.execute(
        update(SupplierQuote)
        .where(SupplierQuote.id == q.id, SupplierQuote.status == "PENDING")
        .values(status=wanted, decided_at=datetime.now(timezone.utc))
        .execution_options(synchronize_session=False)
    )
    db.commit()
    db.refresh(q)
    if res.rowcount != 1 and q.status != wanted:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"This quote was already {q.status.lower()}.")
    return _out(campaign, q)
