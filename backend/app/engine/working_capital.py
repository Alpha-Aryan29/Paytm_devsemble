"""Working-capital offer for the cash gate (demo; no real Paytm lending API is ever called).

When paid bookings prove demand but the merchant's own cash cannot fund the batch, offer exactly
the shortfall as a short-term advance, capped at a share of the confirmed order pipeline.

Hard Rule #1: integer paise only (basis points, floor division).
Hard Rule #2: pure deterministic Python; the LLM never decides eligibility or amounts.
"""

from dataclasses import dataclass

# Advance limit = 35% of the confirmed (paid) order value.
MAX_PIPELINE_BPS = 3_500
DISCLAIMER = "Demo offer, not a credit decision. No real Paytm lending API is called."


@dataclass(frozen=True)
class LoanOffer:
    eligible: bool
    amount_paise: int  # == shortfall when eligible, else 0
    shortfall_paise: int
    pipeline_paise: int
    limit_paise: int
    reason: str


def loan_offer(
    *,
    demand_passed: bool,
    margin_passed: bool,
    required_cash_paise: int,
    available_cash_paise: int,
    paid_units: int,
    price_paise: int,
    max_bps: int = MAX_PIPELINE_BPS,
) -> LoanOffer:
    for name, v in (("required_cash_paise", required_cash_paise), ("available_cash_paise", available_cash_paise),
                    ("paid_units", paid_units), ("price_paise", price_paise), ("max_bps", max_bps)):
        if not isinstance(v, int) or isinstance(v, bool):
            raise TypeError(f"{name} must be an int (paise / units), got {type(v).__name__}")

    shortfall = max(0, required_cash_paise - available_cash_paise)
    pipeline = max(0, paid_units) * max(0, price_paise)
    limit = pipeline * max_bps // 10_000

    def no(reason: str) -> LoanOffer:
        return LoanOffer(False, 0, shortfall, pipeline, limit, reason)

    if shortfall == 0:
        return no("Cash gate already passes; no working capital needed.")
    if not margin_passed:
        return no("Price does not cover the variable cost, so an advance would only grow the loss.")
    if not demand_passed or paid_units <= 0:
        return no("Advances are offered against paid bookings. Reach the demand target first.")
    if shortfall > limit:
        return no(f"Shortfall is above the limit ({max_bps // 100}% of the paid order value).")
    return LoanOffer(True, shortfall, shortfall, pipeline, limit,
                     "Paid bookings prove demand; the advance covers exactly the cash shortfall.")
