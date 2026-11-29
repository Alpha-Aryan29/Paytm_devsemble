import uuid
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.engine.expiry import EXPIRED_STATE
from app.engine.readiness import evaluate_readiness
from app.models.entities import Campaign, Reservation
from app.schemas.campaign import (
    RefundGuarantee,
    CreateReservationRequest,
    PayReservationRequest,
    PublicCampaignResponse,
    PublicReservationResponse,
)
from app.services.refunds import expire_if_due
from app.services.payments import PAID, PENDING, apply_payment_event, new_mock_event_id

router = APIRouter(prefix="/public/campaigns", tags=["Public Storefront"])

# Campaign states in which the public storefront accepts reservations.
# VALIDATING = published and collecting demand; READY = gates pass; APPROVED = launched.
RESERVABLE_STATES = ("VALIDATING", "READY", "APPROVED")

# Deliberately invalid payee so the demo QR can never move real money (Hard Rule: mock payments only).
DEMO_UPI_PAYEE = "demo.not.real@mock"


@router.get("/{slug}", response_model=PublicCampaignResponse)
def get_public_campaign(
    slug: str,
    db: Session = Depends(get_db),
):
    """Public storefront view of a campaign.

    Hard Rule #4: Public storefront endpoints must never expose costs, margins, or customer lists.
    Only approved public fields: name/title, item_name, prices, terms, deadline, spots left.
    """
    campaign = db.query(Campaign).filter(Campaign.slug == slug).first()
    if not campaign:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Campaign with slug '{slug}' not found.",
        )

    # Disallow draft campaigns from public storefront view
    if campaign.state == "DRAFT":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campaign is not currently available.",
        )

    expire_if_due(db, campaign)  # deadline passed with the gate failing -> tokens refunded

    spots_left = max(0, campaign.max_units - campaign.reserved_units)
    is_active = campaign.state in RESERVABLE_STATES and not _deadline_passed(campaign)

    return PublicCampaignResponse(
        title=campaign.title,
        slug=campaign.slug,
        item_name=campaign.item_name,
        description=campaign.description,
        marketing_copy=campaign.marketing_copy,
        terms=campaign.terms,
        target_price_paise=campaign.target_price_paise,
        base_price_paise=campaign.base_price_paise,
        voucher_deposit_paise=campaign.voucher_deposit_paise,
        voucher_discount_paise=campaign.voucher_discount_paise,
        total_spots=campaign.max_units,
        spots_left=spots_left,
        state=campaign.state,
        ends_at=campaign.ends_at,
        is_active=is_active,
        merchant_name=campaign.merchant.name if campaign.merchant else None,
        copy_hi=campaign.copy_hi if settings.FEATURE_HINDI else None,
        guarantee=_guarantee(db, campaign),
    )


def _deadline_passed(campaign: Campaign) -> bool:
    """Bookings close at the deadline (only enforced together with the auto-refund promise)."""
    if not settings.FEATURE_AUTO_REFUND or campaign.ends_at is None:
        return False
    ends = campaign.ends_at if campaign.ends_at.tzinfo else campaign.ends_at.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) >= ends


def _guarantee(db: Session, campaign: Campaign) -> Optional[RefundGuarantee]:
    """Counts for the storefront trust badge: the batch target and paid units. No costs, no customers."""
    if not settings.FEATURE_AUTO_REFUND or campaign.voucher_deposit_paise <= 0:
        return None
    if campaign.state not in RESERVABLE_STATES and campaign.state != EXPIRED_STATE:
        return None
    reservations = db.query(Reservation).filter(Reservation.campaign_id == campaign.id).all()
    report = evaluate_readiness(campaign, reservations, campaign.merchant)
    return RefundGuarantee(
        target_units=report.buffered_target_units,
        paid_units=report.confirmed_units,
        deadline=campaign.ends_at,
        token_paise=campaign.voucher_deposit_paise,
        refunded=campaign.state == EXPIRED_STATE,
    )


def _upi_uri(campaign: Campaign, reservation: Reservation) -> str:
    """Demo UPI intent shown as a QR. Payee is intentionally invalid; payment is simulated."""
    rupees, paise = divmod(reservation.deposit_paid_paise, 100)
    note = f"Mitra DEMO {reservation.voucher_code}"
    return (
        f"upi://pay?pa={DEMO_UPI_PAYEE}&pn={quote('Mitra Demo (not real)')}"
        f"&am={rupees}.{paise:02d}&cu=INR&tn={quote(note)}"
    )


def _response(campaign: Campaign, r: Reservation, message: str) -> PublicReservationResponse:
    """Customer's own reservation only; never other customers (Hard Rule #4)."""
    unpaid = r.status == PENDING
    return PublicReservationResponse(
        reservation_id=r.id,
        voucher_code=r.voucher_code,
        customer_name=r.customer_name,
        units_reserved=r.units_reserved,
        deposit_paid_paise=r.deposit_paid_paise,
        status=r.status,
        idempotency_key=r.idempotency_key,
        consent_at=r.consent_at,
        created_at=r.created_at,
        message=message,
        sizes=r.sizes,
        is_paid=r.status == PAID,
        upi_uri=_upi_uri(campaign, r) if unpaid else None,
        payment_mode=settings.ENV,
    )


@router.post("/{slug}/reservations", response_model=PublicReservationResponse, status_code=status.HTTP_201_CREATED)
def create_public_reservation(
    slug: str,
    payload: CreateReservationRequest,
    db: Session = Depends(get_db),
):
    """Atomic & idempotent customer reservation (single or group order).

    With FEATURE_UPI_TOKEN on and a token > 0, the reservation is created as PENDING_PAYMENT
    and holds its spots; it counts toward demand only after the mock UPI payment succeeds.

    Hard Rule #1: All money in integer paise.
    Hard Rule #4: Customer privacy maintained.
    Hard Rule #6: Atomic & idempotent (DB transaction + idempotency key).
    Hard Rule #7: Payments are labeled MOCK adapter only.
    """
    if not payload.consent:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Customer consent is required to reserve.",
        )
    if payload.is_group and not settings.FEATURE_BULK_ORDER:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Group orders are switched off.")

    campaign = db.query(Campaign).filter(Campaign.slug == slug).first()
    if not campaign:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Campaign with slug '{slug}' not found.",
        )

    # 1. Idempotency (Hard Rule #6): same key -> same reservation, nothing claimed twice.
    existing = db.query(Reservation).filter(Reservation.idempotency_key == payload.idempotency_key).first()
    if existing:
        return _response(campaign, existing, "Idempotent replay: Returning previously created reservation.")

    expire_if_due(db, campaign)
    if campaign.state == EXPIRED_STATE or _deadline_passed(campaign):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Bookings for this batch have closed (the deadline has passed).",
        )
    if campaign.state not in RESERVABLE_STATES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This campaign is not accepting reservations right now.",
        )

    units = payload.total_units
    token_required = settings.FEATURE_UPI_TOKEN and campaign.voucher_deposit_paise > 0

    # 2. Atomically claim spots (Hard Rule #6). The conditional UPDATE is the guard, so
    # concurrent requests (and whole group orders) can never oversell.
    try:
        claim = db.execute(
            update(Campaign)
            .where(
                Campaign.id == campaign.id,
                Campaign.state.in_(RESERVABLE_STATES),
                Campaign.reserved_units + units <= Campaign.max_units,
            )
            .values(reserved_units=Campaign.reserved_units + units)
            .execution_options(synchronize_session=False)
        )
        if claim.rowcount != 1:
            db.rollback()
            db.refresh(campaign)
            spots_left = max(0, campaign.max_units - campaign.reserved_units)
            what = f"Group order of {units} is too big: " if payload.is_group else "Overselling rejected: "
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"{what}Only {spots_left} spot(s) remaining for this campaign.",
            )

        now = datetime.now(timezone.utc)
        reservation = Reservation(
            campaign_id=campaign.id,
            merchant_id=campaign.merchant_id,
            customer_name=payload.customer_name.strip(),
            customer_phone=payload.customer_phone.strip(),
            customer_email=payload.customer_email,
            units_reserved=units,
            deposit_paid_paise=campaign.voucher_deposit_paise * units,
            sizes=payload.size_breakdown(),
            line_items=[i.model_dump() for i in payload.items] if payload.items else None,
            idempotency_key=payload.idempotency_key,
            voucher_code=f"VOUCH-{uuid.uuid4().hex[:8].upper()}",
            status=PENDING if token_required else PAID,
            consent_at=now,
            paid_at=None if token_required else now,
        )
        db.add(reservation)
        db.commit()
        db.refresh(reservation)
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        # Another request with the same idempotency_key committed first.
        existing = db.query(Reservation).filter(Reservation.idempotency_key == payload.idempotency_key).first()
        if existing:
            return _response(campaign, existing, "Idempotent replay: Returning previously created reservation.")
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Conflict processing reservation. Please retry.")

    if not token_required:
        # Token flow switched off: record the (mock) payment immediately, as before.
        apply_payment_event(
            db,
            event_id=new_mock_event_id(),
            merchant_id=campaign.merchant_id,
            amount_paise=reservation.deposit_paid_paise,
            reservation=reservation,
            provider_ref="PAYTM_MOCK_ADAPTER_CONFIRMED",
        )
        return _response(campaign, reservation, "Reservation confirmed! Advance token recorded (demo payment, ENV=MOCK).")

    return _response(
        campaign,
        reservation,
        "Spots held. Pay the advance token to confirm your reservation (demo payment, ENV=MOCK).",
    )


@router.post("/{slug}/reservations/{voucher_code}/pay", response_model=PublicReservationResponse)
def pay_reservation_token(
    slug: str,
    voucher_code: str,
    payload: PayReservationRequest,
    db: Session = Depends(get_db),
):
    """Simulate a successful Paytm UPI payment of the advance token (MOCK adapter only).

    The amount is set by the server (the reservation's token), never by the client.
    Replaying the same event_id, or paying an already-paid reservation, changes nothing.
    """
    if settings.ENV.lower() == "production":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="MOCK payments are disabled in production.")

    campaign = db.query(Campaign).filter(Campaign.slug == slug).first()
    reservation: Optional[Reservation] = None
    if campaign:
        reservation = (
            db.query(Reservation)
            .filter(Reservation.campaign_id == campaign.id, Reservation.voucher_code == voucher_code)
            .first()
        )
    if not campaign or not reservation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reservation not found.")
    if reservation.status == "CANCELLED":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This reservation was cancelled.")
    if reservation.status == PAID:
        return _response(campaign, reservation, "Already paid. Your reservation is confirmed.")

    outcome = apply_payment_event(
        db,
        event_id=payload.event_id,
        merchant_id=campaign.merchant_id,
        amount_paise=reservation.deposit_paid_paise,
        reservation=reservation,
        provider_ref="PAYTM_UPI_MOCK_SUCCESS",
    )
    db.refresh(reservation)
    msg = "Payment received (demo). Your reservation is confirmed!" if reservation.status == PAID else outcome.message
    return _response(campaign, reservation, msg)
