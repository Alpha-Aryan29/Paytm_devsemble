import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.entities import Campaign, PaymentEvent, Reservation
from app.schemas.campaign import (
    CreateReservationRequest,
    PublicCampaignResponse,
    PublicReservationResponse,
)

router = APIRouter(prefix="/public/campaigns", tags=["Public Storefront"])

# Campaign states in which the public storefront accepts reservations.
# VALIDATING = published and collecting demand; READY = gates pass; APPROVED = launched.
RESERVABLE_STATES = ("VALIDATING", "READY", "APPROVED")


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

    spots_left = max(0, campaign.max_units - campaign.reserved_units)
    is_active = campaign.state in RESERVABLE_STATES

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
    )


@router.post("/{slug}/reservations", response_model=PublicReservationResponse, status_code=status.HTTP_201_CREATED)
def create_public_reservation(
    slug: str,
    payload: CreateReservationRequest,
    db: Session = Depends(get_db),
):
    """Atomic & idempotent customer voucher reservation.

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

    # Fetch campaign
    campaign = db.query(Campaign).filter(Campaign.slug == slug).first()
    if not campaign:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Campaign with slug '{slug}' not found.",
        )

    # 1. Idempotency Check (Hard Rule #6)
    # If the same idempotency key was already submitted, return the existing reservation
    existing_reservation = (
        db.query(Reservation)
        .filter(Reservation.idempotency_key == payload.idempotency_key)
        .first()
    )
    if existing_reservation:
        return PublicReservationResponse(
            reservation_id=existing_reservation.id,
            voucher_code=existing_reservation.voucher_code,
            customer_name=existing_reservation.customer_name,
            units_reserved=existing_reservation.units_reserved,
            deposit_paid_paise=existing_reservation.deposit_paid_paise,
            status=existing_reservation.status,
            idempotency_key=existing_reservation.idempotency_key,
            consent_at=existing_reservation.consent_at,
            created_at=existing_reservation.created_at,
            message="Idempotent replay: Returning previously confirmed reservation.",
        )

    if campaign.state not in RESERVABLE_STATES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This campaign is not accepting reservations right now.",
        )

    # 2. Atomically claim spots (Hard Rule #6).
    # A single conditional UPDATE is the guard: it only succeeds if the campaign is still
    # live and has room, so concurrent requests can never oversell.
    try:
        claim = db.execute(
            update(Campaign)
            .where(
                Campaign.id == campaign.id,
                Campaign.state.in_(RESERVABLE_STATES),
                Campaign.reserved_units + payload.units <= Campaign.max_units,
            )
            .values(reserved_units=Campaign.reserved_units + payload.units)
            .execution_options(synchronize_session=False)
        )
        if claim.rowcount != 1:
            db.rollback()
            db.refresh(campaign)
            spots_left = max(0, campaign.max_units - campaign.reserved_units)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Overselling rejected: Only {spots_left} spot(s) remaining for this campaign.",
            )

        now = datetime.now(timezone.utc)
        deposit_amount = campaign.voucher_deposit_paise * payload.units
        voucher_code = f"VOUCH-{uuid.uuid4().hex[:8].upper()}"

        reservation = Reservation(
            campaign_id=campaign.id,
            merchant_id=campaign.merchant_id,
            customer_name=payload.customer_name,
            customer_phone=payload.customer_phone,
            customer_email=payload.customer_email,
            units_reserved=payload.units,
            deposit_paid_paise=deposit_amount,
            idempotency_key=payload.idempotency_key,
            voucher_code=voucher_code,
            status="CONFIRMED",
            consent_at=now,
        )
        db.add(reservation)
        db.flush()  # Generate reservation.id

        # Hard Rule #7: Create labeled MOCK PaymentEvent
        payment_event = PaymentEvent(
            event_id=f"EVT-MOCK-{uuid.uuid4().hex[:12].upper()}",
            reservation_id=reservation.id,
            merchant_id=campaign.merchant_id,
            amount_paise=deposit_amount,
            currency="INR",
            status="SUCCESS",
            payment_method="UPI_MOCK",
            mock_provider_ref="PAYTM_MOCK_ADAPTER_CONFIRMED",
        )
        db.add(payment_event)

        db.commit()
        db.refresh(reservation)

        return PublicReservationResponse(
            reservation_id=reservation.id,
            voucher_code=reservation.voucher_code,
            customer_name=reservation.customer_name,
            units_reserved=reservation.units_reserved,
            deposit_paid_paise=reservation.deposit_paid_paise,
            status=reservation.status,
            idempotency_key=reservation.idempotency_key,
            consent_at=reservation.consent_at,
            created_at=reservation.created_at,
            message="Reservation confirmed! Advance token recorded (demo payment, ENV=MOCK).",
        )
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        # Handle race condition where another concurrent request with the same idempotency_key committed first
        existing_res = (
            db.query(Reservation)
            .filter(Reservation.idempotency_key == payload.idempotency_key)
            .first()
        )
        if existing_res:
            return PublicReservationResponse(
                reservation_id=existing_res.id,
                voucher_code=existing_res.voucher_code,
                customer_name=existing_res.customer_name,
                units_reserved=existing_res.units_reserved,
                deposit_paid_paise=existing_res.deposit_paid_paise,
                status=existing_res.status,
                idempotency_key=existing_res.idempotency_key,
                consent_at=existing_res.consent_at,
                created_at=existing_res.created_at,
                message="Idempotent replay: Returning previously confirmed reservation.",
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Conflict processing reservation. Please retry.",
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process reservation: {str(e)}",
        )
