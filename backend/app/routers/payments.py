"""MOCK Payment Adapter.

Hard Rule #7: Payments are a labeled MOCK adapter only.
Hard Rule #1: All money stored as integer paise.

- POST /api/payments/mock-event: accepts a unique event_id; duplicates are ignored (idempotent).
- Endpoint is REFUSED entirely when ENV=production.
- Reservations and payments are tracked separately (PaymentEvent is its own entity).
"""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models.entities import Merchant, Reservation
from app.services.payments import apply_payment_event

router = APIRouter(prefix="/api/payments", tags=["Payments [MOCK]"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class MockPaymentEventRequest(BaseModel):
    event_id: str = Field(description="Unique event identifier (client-generated)")
    reservation_id: Optional[int] = Field(
        default=None,
        description="Optional link to a reservation. Payments are tracked independently.",
    )
    merchant_id: int
    amount_paise: int = Field(gt=0, description="Payment amount in integer paise (Rule #1)")
    status: str = Field(
        default="SUCCESS",
        pattern="^(SUCCESS|FAILED|PENDING|REFUNDED)$",
        description="Payment outcome",
    )


class MockPaymentEventResponse(BaseModel):
    id: int
    event_id: str
    reservation_id: Optional[int] = None
    merchant_id: int
    amount_paise: int
    currency: str
    status: str
    payment_method: str
    mock_provider_ref: Optional[str] = None
    created_at: Optional[datetime] = None
    is_duplicate: bool = False
    message: str = ""


# ---------------------------------------------------------------------------
# Guard: refuse if ENV=production
# ---------------------------------------------------------------------------

def _refuse_in_production() -> None:
    """Hard guard: the MOCK payment endpoint must never be available in production."""
    if settings.ENV.lower() == "production":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="MOCK payment endpoint is disabled in production environment.",
        )


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------

@router.post("/mock-event", response_model=MockPaymentEventResponse)
def create_mock_payment_event(
    payload: MockPaymentEventRequest,
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """Record a MOCK payment event with a unique event_id.

    - Duplicate event_ids are silently ignored and return the existing event.
    - Refused entirely when ENV=production.
    - Payments and reservations are tracked separately.
    """
    _refuse_in_production()

    # Merchant ownership check (Hard Rule #5)
    eff_merchant_id = x_merchant_id or payload.merchant_id
    if payload.merchant_id != eff_merchant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Merchant ID mismatch.",
        )

    merchant = db.query(Merchant).filter(Merchant.id == payload.merchant_id).first()
    if not merchant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Merchant {payload.merchant_id} not found.",
        )

    # Optional: validate reservation exists and belongs to merchant
    reservation = None
    if payload.reservation_id is not None:
        reservation = (
            db.query(Reservation)
            .filter(
                Reservation.id == payload.reservation_id,
                Reservation.merchant_id == merchant.id,
            )
            .first()
        )
        if not reservation:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Reservation {payload.reservation_id} not found for merchant {merchant.id}.",
            )

    # Idempotent by event_id; a SUCCESS for the exact token amount confirms a pending reservation.
    outcome = apply_payment_event(
        db,
        event_id=payload.event_id,
        merchant_id=merchant.id,
        amount_paise=payload.amount_paise,
        status=payload.status,
        reservation=reservation,
    )
    e = outcome.event
    return MockPaymentEventResponse(
        id=e.id,
        event_id=e.event_id,
        reservation_id=e.reservation_id,
        merchant_id=e.merchant_id,
        amount_paise=e.amount_paise,
        currency=e.currency,
        status=e.status,
        payment_method=e.payment_method,
        mock_provider_ref=e.mock_provider_ref,
        created_at=e.created_at,
        is_duplicate=outcome.is_duplicate,
        message=("Duplicate event_id — returning existing payment event." if outcome.is_duplicate
                 else f"{outcome.message} [ENV={settings.ENV}]"),
    )
