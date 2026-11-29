"""MITRA Pure Deterministic Economics Engine.

Hard Rule #1: All money is stored and computed strictly as integer paise.
Hard Rule #2: Financial computation and break-even analysis live here as pure Python.
"""

import math
from typing import Any, Dict, List


def contribution_per_unit(price_paise: int, variable_cost_paise: int) -> int:
    """Calculate unit contribution margin in paise.

    Raises:
        ValueError: If price <= variable_cost (non-viable unit economics).
        TypeError: If inputs are not integers.
    """
    if not isinstance(price_paise, int) or not isinstance(variable_cost_paise, int):
        raise TypeError("Prices and costs must be integer paise.")

    if price_paise <= variable_cost_paise:
        raise ValueError(
            f"Price ({price_paise} paise) must be strictly greater than variable cost "
            f"({variable_cost_paise} paise)."
        )

    return price_paise - variable_cost_paise


def break_even_units(fixed_cost_paise: int, contribution_paise: int) -> int:
    """Calculate break-even units using ceiling division.

    Args:
        fixed_cost_paise: Total fixed costs in integer paise (>= 0).
        contribution_paise: Unit contribution margin in integer paise (> 0).

    Returns:
        Integer number of units required to break even (ceil division).

    Raises:
        ValueError: If contribution <= 0 or fixed_cost < 0.
        TypeError: If inputs are not integers.
    """
    if not isinstance(fixed_cost_paise, int) or not isinstance(contribution_paise, int):
        raise TypeError("Fixed cost and contribution must be integer paise.")

    if contribution_paise <= 0:
        raise ValueError(
            f"Contribution must be strictly positive to calculate break-even (got {contribution_paise} paise)."
        )

    if fixed_cost_paise < 0:
        raise ValueError(f"Fixed cost cannot be negative (got {fixed_cost_paise} paise).")

    if fixed_cost_paise == 0:
        return 0

    # Exact ceiling division for integers without float inaccuracies
    return (fixed_cost_paise + contribution_paise - 1) // contribution_paise


def buffered_target(break_even: int, buffer_pct: float) -> int:
    """Calculate safety-buffered target units.

    Args:
        break_even: Break-even units count (>= 0).
        buffer_pct: Safety buffer percentage (e.g. 0.20 or 20 for 20%).

    Returns:
        Ceil(break_even * (1 + buffer_pct)).
    """
    if not isinstance(break_even, int):
        raise TypeError("Break-even units must be an integer.")

    if break_even < 0:
        raise ValueError(f"Break-even units cannot be negative (got {break_even}).")

    if buffer_pct < 0:
        raise ValueError(f"Buffer percentage cannot be negative (got {buffer_pct}).")

    # If passed as 20 for 20%, normalize to 0.20
    normalized_buffer = buffer_pct / 100.0 if buffer_pct > 1.0 else buffer_pct

    # math.ceil(break_even * (1 + normalized_buffer))
    # We also guard slight floating point representations like 21.600000000000005
    target = math.ceil(round(break_even * (1.0 + normalized_buffer), 9))
    return int(target)


def projected_contribution(
    units: int,
    price_paise: int,
    variable_cost_paise: int,
    fixed_cost_paise: int,
) -> int:
    """Calculate projected net contribution / profit in integer paise.

    Formula: units * (price - variable_cost) - fixed_cost.
    """
    if not isinstance(units, int):
        raise TypeError("Units must be an integer.")

    contribution = contribution_per_unit(price_paise, variable_cost_paise)
    return (units * contribution) - fixed_cost_paise


def fulfilled_after_cancellations(reserved_units: int, cancellation_pct: int) -> int:
    """Units actually fulfilled when cancellation_pct % of reservations drop out.

    Cancellations are rounded UP (pessimistic): 60 reserved at 10% -> 6 cancel -> 54 fulfilled.
    Integer-only; cancellation_pct is a whole percent 0..100.
    """
    if not isinstance(reserved_units, int) or not isinstance(cancellation_pct, int):
        raise TypeError("Units and cancellation_pct must be integers.")
    if reserved_units < 0:
        raise ValueError("Reserved units cannot be negative.")
    if not 0 <= cancellation_pct <= 100:
        raise ValueError("cancellation_pct must be between 0 and 100.")
    cancelled = (reserved_units * cancellation_pct + 99) // 100
    return reserved_units - cancelled


def reservations_needed(fulfilled_target: int, cancellation_pct: int, limit: int = 100_000) -> int:
    """Smallest reservation count whose fulfilled units (after cancellations) reach the target."""
    if fulfilled_target <= 0:
        return 0
    if cancellation_pct >= 100:
        raise ValueError("With 100% cancellations no reservation count reaches the target.")
    # Start from the integer lower bound and step up; exact under the rounding rule above.
    r = (fulfilled_target * 100) // (100 - cancellation_pct)
    while fulfilled_after_cancellations(r, cancellation_pct) < fulfilled_target:
        r += 1
        if r > limit:
            raise ValueError("Target not reachable within limit.")
    return r


def profit_curve(
    max_reserved: int,
    price_paise: int,
    variable_cost_paise: int,
    fixed_cost_paise: int,
    cancellation_pct: int = 0,
    points: int = 25,
) -> List[Dict[str, int]]:
    """Net contribution (paise) vs reservations, for the what-if chart. Integer-only."""
    contribution = contribution_per_unit(price_paise, variable_cost_paise)
    if max_reserved < 1:
        max_reserved = 1
    step = max(1, (max_reserved + points - 1) // points)
    xs = list(range(0, max_reserved + 1, step))
    if xs[-1] != max_reserved:
        xs.append(max_reserved)
    return [
        {
            "reserved_units": x,
            "fulfilled_units": (f := fulfilled_after_cancellations(x, cancellation_pct)),
            "net_contribution_paise": f * contribution - fixed_cost_paise,
        }
        for x in xs
    ]


def stress_table(
    units_list: List[int],
    price_paise: int,
    variable_cost_paise: int,
    fixed_cost_paise: int,
) -> List[Dict[str, Any]]:
    """Generate sensitivity / stress test table across varying unit volumes.

    All monetary outputs are in integer paise.
    """
    contribution = contribution_per_unit(price_paise, variable_cost_paise)
    table = []

    for u in units_list:
        if not isinstance(u, int) or u < 0:
            raise ValueError(f"Unit values in stress table must be non-negative integers (got {u}).")

        revenue = u * price_paise
        variable_total = u * variable_cost_paise
        total_cost = variable_total + fixed_cost_paise
        net_profit = (u * contribution) - fixed_cost_paise

        table.append({
            "units": u,
            "revenue_paise": revenue,
            "variable_cost_paise": variable_total,
            "fixed_cost_paise": fixed_cost_paise,
            "total_cost_paise": total_cost,
            "net_contribution_paise": net_profit,
            "is_profitable": net_profit >= 0,
        })

    return table


def contribution_report(
    paid_units: int,
    price_paise: int,
    variable_cost_paise: int,
    fixed_cost_paise: int,
    tokens_collected_paise: int,
) -> Dict[str, int]:
    """Campaign P&L if every paid reservation is fulfilled. Integer paise throughout."""
    if not isinstance(paid_units, int) or paid_units < 0:
        raise ValueError("paid_units must be a non-negative integer.")
    revenue = paid_units * price_paise
    variable = paid_units * variable_cost_paise
    return {
        "paid_units": paid_units,
        "revenue_paise": revenue,
        "variable_cost_paise": variable,
        "fixed_cost_paise": fixed_cost_paise,
        "net_contribution_paise": revenue - variable - fixed_cost_paise,
        "tokens_collected_paise": tokens_collected_paise,
        "balance_due_at_pickup_paise": revenue - tokens_collected_paise,
    }
