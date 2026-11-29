"""MOCK payment application (Hard Rule: mock adapter only, never real Paytm APIs).

A reservation's status is the single source of truth for demand:
  PENDING_PAYMENT --(SUCCESS event for the exact token amount)--> CONFIRMED
The launch gate counts CONFIRMED units only. Events are stored by unique event_id, so a
replayed event is a no-op, and a second event for an already-paid reservation never
counts it twice.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.entities import PaymentEvent, Reservation

PENDING = "PENDING_PAYMENT"
PAID = "CONFIRMED"


@dataclass
class PaymentOutcome:
    event: PaymentEvent
    is_duplicate: bool       # event_id seen before; nothing changed
    newly_paid: bool         # this event moved the reservation PENDING_PAYMENT -> CONFIRMED
    message: str


def new_mock_event_id() -> str:
    return f"EVT-MOCK-{uuid.uuid4().hex[:12].upper()}"


def apply_payment_event(
    db: Session,
    *,
    event_id: str,
    merchant_id: int,
    amount_paise: int,
    status: str = "SUCCESS",
    reservation: Optional[Reservation] = None,
    provider_ref: Optional[str] = None,
) -> PaymentOutcome:
    """Record a mock payment event idempotently and, if it pays a pending token, confirm it.

    Commits the session. Safe to call concurrently with the same event_id.
    """
    existing = db.query(PaymentEvent).filter(PaymentEvent.event_id == event_id).first()
    if existing:
        return PaymentOutcome(existing, True, False, "Duplicate event_id: nothing changed.")

    event = PaymentEvent(
        event_id=event_id,
        reservation_id=reservation.id if reservation else None,
        merchant_id=merchant_id,
        amount_paise=amount_paise,
        currency="INR",
        status=status,
        payment_method="UPI_MOCK",
        mock_provider_ref=provider_ref or f"MOCK-{uuid.uuid4().hex[:12].upper()}",
    )
    db.add(event)

    newly_paid = False
    message = "MOCK payment event recorded."
    if reservation is not None and status == "SUCCESS":
        if reservation.status == PENDING and amount_paise == reservation.deposit_paid_paise:
            reservation.status = PAID
            reservation.paid_at = datetime.now(timezone.utc)
            newly_paid = True
            message = "Advance token paid (demo payment). Reservation confirmed."
        elif reservation.status == PENDING:
            message = "Amount does not match the advance token; reservation stays unpaid."
        elif reservation.status == PAID:
            message = "Reservation was already paid; not counted again."

    try:
        db.commit()
    except IntegrityError:
        # Another request inserted the same event_id first.
        db.rollback()
        existing = db.query(PaymentEvent).filter(PaymentEvent.event_id == event_id).one()
        return PaymentOutcome(existing, True, False, "Duplicate event_id (concurrent): nothing changed.")

    db.refresh(event)
    if reservation is not None:
        db.refresh(reservation)
    return PaymentOutcome(event, False, newly_paid, message)
