"""Apply the deadline auto-refund through the MOCK payment adapter (never a real Paytm API).

The decision is made in engine/expiry.py. This module makes it atomic and idempotent:
  * the campaign moves to EXPIRED_REFUNDED with one conditional UPDATE (only one caller wins);
  * each refund is a PaymentEvent with event_id "refund:<reservation id>" (unique), so a retry or a
    concurrent caller can never refund a token twice;
  * everything commits in one transaction.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.engine.expiry import EXPIRED_STATE, decide_expiry, plan_refunds, refund_event_id
from app.engine.readiness import evaluate_readiness
from app.models.entities import Campaign, Merchant, PaymentEvent, Reservation

REFUNDED = "REFUNDED"


@dataclass
class ExpiryOutcome:
    action: str  # "REFUNDED" | "ALREADY_REFUNDED" | "NONE"
    reason: str
    state: str
    refunded_reservations: int
    refunded_paise: int
    released_holds: int


def _summary(db: Session, campaign: Campaign, action: str, reason: str) -> ExpiryOutcome:
    rows = db.query(Reservation).filter(Reservation.campaign_id == campaign.id).all()
    refunded = [r for r in rows if r.status == REFUNDED]
    released = [r for r in rows if r.status == "CANCELLED" and r.refunded_at is not None]
    return ExpiryOutcome(
        action=action,
        reason=reason,
        state=campaign.state,
        refunded_reservations=len(refunded),
        refunded_paise=sum(r.deposit_paid_paise for r in refunded),
        released_holds=len(released),
    )


def expire_and_refund(
    db: Session,
    campaign: Campaign,
    *,
    now: Optional[datetime] = None,
    simulate_deadline: bool = False,
) -> ExpiryOutcome:
    now = now or datetime.now(timezone.utc)
    if campaign.state == EXPIRED_STATE:
        return _summary(db, campaign, "ALREADY_REFUNDED", "Tokens were already refunded.")

    merchant = db.query(Merchant).filter(Merchant.id == campaign.merchant_id).first()
    reservations = db.query(Reservation).filter(Reservation.campaign_id == campaign.id).all()
    report = evaluate_readiness(campaign, reservations, merchant)
    decision = decide_expiry(
        campaign.state, campaign.ends_at, now, report.is_ready, simulate_deadline=simulate_deadline
    )
    if not decision.refund:
        return _summary(db, campaign, "NONE", decision.reason)

    plan = plan_refunds(reservations)
    seen_state = campaign.state
    try:
        # The conditional UPDATE is the lock: a concurrent caller gets rowcount 0 and stops here.
        flipped = db.execute(
            update(Campaign)
            .where(Campaign.id == campaign.id, Campaign.state == seen_state)
            .values(state=EXPIRED_STATE, reserved_units=0)
            .execution_options(synchronize_session=False)
        )
        if flipped.rowcount != 1:
            db.rollback()
            db.refresh(campaign)
            return _summary(db, campaign, "ALREADY_REFUNDED", "Another request already ran the refund.")

        by_id = {r.id: r for r in reservations}
        done = {
            e for (e,) in db.query(PaymentEvent.event_id)
            .filter(PaymentEvent.event_id.in_([refund_event_id(line.reservation_id) for line in plan.lines]))
            .all()
        }
        for line in plan.lines:
            event_id = refund_event_id(line.reservation_id)
            if event_id not in done:
                db.add(PaymentEvent(
                    event_id=event_id,
                    reservation_id=line.reservation_id,
                    merchant_id=campaign.merchant_id,
                    amount_paise=line.amount_paise,
                    currency="INR",
                    status=REFUNDED,
                    payment_method="UPI_MOCK",
                    mock_provider_ref="PAYTM_MOCK_AUTO_REFUND",
                ))
            r = by_id[line.reservation_id]
            r.status = REFUNDED
            r.refunded_at = now
        for rid in plan.released_hold_ids:
            r = by_id[rid]
            r.status = "CANCELLED"
            r.refunded_at = now  # marks "released by the deadline", not a money movement
        db.commit()
    except IntegrityError:
        db.rollback()
        db.refresh(campaign)
        return _summary(db, campaign, "ALREADY_REFUNDED", "Another request already ran the refund.")

    db.refresh(campaign)
    return _summary(db, campaign, "REFUNDED", decision.reason)


def expire_if_due(db: Session, campaign: Campaign, now: Optional[datetime] = None) -> bool:
    """Run the deadline refund lazily (on readiness / storefront reads). No scheduler needed.

    Cheap when nothing is due: the gate is only evaluated once the deadline has passed.
    Returns True if this call refunded the campaign.
    """
    from app.config import settings
    from app.engine.expiry import EXPIRABLE_STATES, _utc

    if not settings.FEATURE_AUTO_REFUND or campaign.state not in EXPIRABLE_STATES or campaign.ends_at is None:
        return False
    now = now or datetime.now(timezone.utc)
    if _utc(now) < _utc(campaign.ends_at):
        return False
    return expire_and_refund(db, campaign, now=now).action == "REFUNDED"
