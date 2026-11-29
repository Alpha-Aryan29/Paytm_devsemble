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
