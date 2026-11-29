"""Supplier quote: what the batch earns at the rate the supplier quoted (pure, integer paise).

The supplier's reply is simulated in the demo (ENV=MOCK): a bulk rate derived from the planned
unit cost. Everything that decides approval is computed here, never by the LLM.
"""

from dataclasses import dataclass

# (minimum units, discount in basis points) - bigger orders get a better rate
BULK_DISCOUNTS_BPS = ((50, 500), (25, 300))
DEMO_SUPPLIER_NAME = "Ludhiana Knit Mills (demo supplier)"


def _int(name: str, v) -> int:
    if not isinstance(v, int) or isinstance(v, bool):
        raise TypeError(f"{name} must be an int (paise / units), got {type(v).__name__}")
    return v


def demo_supplier_rate(units: int, planned_unit_cost_paise: int) -> int:
    """Per-unit rate the demo supplier quotes: bulk discount, rounded DOWN to a whole rupee."""
    units, cost = _int("units", units), _int("planned_unit_cost_paise", planned_unit_cost_paise)
    if units <= 0 or cost <= 0:
        raise ValueError("units and planned_unit_cost_paise must be positive")
    bps = next((d for min_units, d in BULK_DISCOUNTS_BPS if units >= min_units), 0)
    discounted = cost - cost * bps // 10_000
    return max(100, discounted // 100 * 100)


@dataclass(frozen=True)
class QuoteEvaluation:
    units: int
    unit_quote_paise: int
    quote_total_paise: int
    planned_unit_cost_paise: int
    revenue_paise: int
    fixed_cost_paise: int
    profit_paise: int
    planned_profit_paise: int
    profit_change_paise: int
    margin_bps: int  # profit / revenue, basis points
    approvable: bool
    verdict: str


def evaluate_quote(*, units: int, price_paise: int, unit_quote_paise: int,
                   planned_unit_cost_paise: int, fixed_cost_paise: int) -> QuoteEvaluation:
    units, price = _int("units", units), _int("price_paise", price_paise)
    quote, planned = _int("unit_quote_paise", unit_quote_paise), _int("planned_unit_cost_paise", planned_unit_cost_paise)
    fixed = _int("fixed_cost_paise", fixed_cost_paise)
    revenue = units * price
    total = units * quote
    profit = revenue - total - fixed
    planned_profit = revenue - units * planned - fixed
    change = profit - planned_profit
    margin_bps = profit * 10_000 // revenue if revenue > 0 else 0
    approvable = profit > 0
    if not approvable:
        verdict = "At this rate the batch loses money. Ask the supplier for a better rate before approving."
    elif change > 0:
        verdict = "Better than planned: the bulk rate adds to your profit."
    elif change == 0:
        verdict = "Same as planned."
    else:
        verdict = "Costlier than planned, but the batch is still profitable."
    return QuoteEvaluation(units, quote, total, planned, revenue, fixed, profit, planned_profit, change,
                           margin_bps, approvable, verdict)
