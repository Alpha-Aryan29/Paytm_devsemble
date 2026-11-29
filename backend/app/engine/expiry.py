"""Campaign deadline and auto-refund decisions ("Zero-risk guarantee").

Pure Python, integer paise (Hard Rules #1, #2). The service layer applies the result through
the mock payment adapter; this module only decides.

Rule: when the booking deadline passes and the launch gate does NOT pass, the batch is off.
Every paid advance token is refunded in full and unpaid holds are released. If the gate passes
at the deadline nothing is refunded: the merchant launches instead.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, List, Optional

# Campaign states that can still expire. Launched (APPROVED and later) campaigns never auto-refund.
EXPIRABLE_STATES = ("VALIDATING", "READY", "PAUSED")
EXPIRED_STATE = "EXPIRED_REFUNDED"

PAID_STATUSES = ("CONFIRMED",)
HOLD_STATUSES = ("PENDING_PAYMENT",)


def _utc(dt: datetime) -> datetime:
    # SQLite returns naive datetimes; they are stored as UTC.
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def refund_event_id(reservation_id: int) -> str:
    """Idempotency key for a reservation's refund: one refund per reservation, ever."""
    return f"refund:{reservation_id}"


@dataclass(frozen=True)
class ExpiryDecision:
    deadline_reached: bool
    refund: bool
    reason: str


def decide_expiry(
    state: str,
    ends_at: Optional[datetime],
    now: datetime,
    gate_ready: bool,
    *,
    simulate_deadline: bool = False,
) -> ExpiryDecision:
    """Decide whether a campaign's tokens must be refunded now.

    `simulate_deadline` treats the deadline as reached (demo button; the router allows it in MOCK only).
    """
    if state == EXPIRED_STATE:
        return ExpiryDecision(True, False, "Deadline passed earlier; tokens were already refunded.")
    if state not in EXPIRABLE_STATES:
        return ExpiryDecision(False, False, f"Campaign is {state}; the deadline refund does not apply.")
    reached = simulate_deadline or (ends_at is not None and _utc(now) >= _utc(ends_at))
    if not reached:
        return ExpiryDecision(False, False, "Booking deadline not reached yet.")
    if gate_ready:
        return ExpiryDecision(True, False, "Deadline reached and the launch gate passes: launch, no refund.")
    return ExpiryDecision(
        True, True, "Deadline reached and the launch gate did not pass: refund every advance token."
    )


@dataclass(frozen=True)
class RefundLine:
    reservation_id: int
    amount_paise: int


@dataclass(frozen=True)
class RefundPlan:
    lines: List[RefundLine] = field(default_factory=list)
    released_hold_ids: List[int] = field(default_factory=list)

    @property
    def total_paise(self) -> int:
        return sum(line.amount_paise for line in self.lines)


def _get(obj: Any, key: str, default: Any = None) -> Any:
    return obj.get(key, default) if isinstance(obj, dict) else getattr(obj, key, default)


def plan_refunds(reservations: List[Any]) -> RefundPlan:
    """Full refund of the token actually paid on each paid reservation; release unpaid holds."""
    lines, holds = [], []
    for r in reservations:
        status = _get(r, "status")
        if status in PAID_STATUSES:
            amount = int(_get(r, "deposit_paid_paise", 0) or 0)
            if amount > 0:
                lines.append(RefundLine(int(_get(r, "id")), amount))
            else:
                holds.append(int(_get(r, "id")))  # nothing was paid: just cancel it
        elif status in HOLD_STATUSES:
            holds.append(int(_get(r, "id")))
    return RefundPlan(lines, holds)
