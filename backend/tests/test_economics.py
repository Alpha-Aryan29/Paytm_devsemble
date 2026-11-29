import pytest
from app.engine.economics import (
    contribution_per_unit,
    break_even_units,
    buffered_target,
    projected_contribution,
    stress_table,
)


def test_exact_expected_values():
    """Verify exact values specified in prompt:

    price=49900, variable=22000, fixed=500000
    → contribution 27900, break-even 18, buffered target (20%) 22,
      60 units → 1174000 paise (₹11,740),
      10 units → -221000,
      18 units → 2200,
      45 units → 755500.
    """
    price = 49900
    variable = 22000
    fixed = 500000

    # 1. Contribution per unit
    contrib = contribution_per_unit(price, variable)
    assert contrib == 27900

    # 2. Break-even units (ceil(500000 / 27900) = 18)
    be = break_even_units(fixed, contrib)
    assert be == 18

    # 3. Buffered target (20% safety margin -> ceil(18 * 1.2) = 22)
    # Test with both 0.20 and 20
    bt1 = buffered_target(be, 0.20)
    bt2 = buffered_target(be, 20)
    assert bt1 == 22
    assert bt2 == 22

    # 4. Projected contributions at varying unit volumes
    # 60 units -> 1174000 paise (₹11,740)
    assert projected_contribution(60, price, variable, fixed) == 1174000

    # 10 units -> -221000 paise
    assert projected_contribution(10, price, variable, fixed) == -221000

    # 18 units -> 2200 paise
    assert projected_contribution(18, price, variable, fixed) == 2200

    # 45 units -> 755500 paise
    assert projected_contribution(45, price, variable, fixed) == 755500


def test_stress_table_output():
    price = 49900
    variable = 22000
    fixed = 500000
    units_list = [10, 18, 45, 60]

    table = stress_table(units_list, price, variable, fixed)
    assert len(table) == 4

    # 10 units: net contribution -221000, not profitable
    row_10 = table[0]
    assert row_10["units"] == 10
    assert row_10["revenue_paise"] == 499000
    assert row_10["variable_cost_paise"] == 220000
    assert row_10["fixed_cost_paise"] == 500000
    assert row_10["total_cost_paise"] == 720000
    assert row_10["net_contribution_paise"] == -221000
    assert row_10["is_profitable"] is False

    # 18 units: net contribution +2200, profitable
    row_18 = table[1]
    assert row_18["units"] == 18
    assert row_18["net_contribution_paise"] == 2200
    assert row_18["is_profitable"] is True

    # 45 units: net contribution +755500
    row_45 = table[2]
    assert row_45["units"] == 45
    assert row_45["net_contribution_paise"] == 755500
    assert row_45["is_profitable"] is True

    # 60 units: net contribution +1174000
    row_60 = table[3]
    assert row_60["units"] == 60
    assert row_60["net_contribution_paise"] == 1174000
    assert row_60["is_profitable"] is True


def test_price_less_than_or_equal_to_variable_cost_rejected():
    # price < variable_cost
    with pytest.raises(ValueError, match="Price .* must be strictly greater than variable cost"):
        contribution_per_unit(20000, 25000)

    # price == variable_cost
    with pytest.raises(ValueError, match="Price .* must be strictly greater than variable cost"):
        contribution_per_unit(22000, 22000)

    # Break-even with non-positive contribution
    with pytest.raises(ValueError, match="Contribution must be strictly positive"):
        break_even_units(500000, 0)

    with pytest.raises(ValueError, match="Contribution must be strictly positive"):
        break_even_units(500000, -100)


def test_fixed_cost_zero():
    # If fixed cost is 0, break-even is 0 units
    contrib = contribution_per_unit(49900, 22000)
    assert break_even_units(0, contrib) == 0
    assert buffered_target(0, 0.20) == 0

    # Projected contribution with fixed cost 0
    assert projected_contribution(10, 49900, 22000, 0) == 10 * 27900


def test_rounding_edge_cases():
    # Exact multiple: 55800 / 27900 = exactly 2.0 -> break_even = 2
    assert break_even_units(55800, 27900) == 2

    # 1 paise above exact multiple: 55801 / 27900 = 2.000035... -> ceil is 3
    assert break_even_units(55801, 27900) == 3

    # 1 paise below exact multiple: 55799 / 27900 = 1.99996... -> ceil is 2
    assert break_even_units(55799, 27900) == 2

    # Minimal positive fixed cost
    assert break_even_units(1, 27900) == 1

    # Buffered target edge cases
    # break_even = 10, buffer_pct = 0.0 -> 10
    assert buffered_target(10, 0.0) == 10

    # break_even = 10, buffer_pct = 0.01 (1%) -> ceil(10.1) = 11
    assert buffered_target(10, 0.01) == 11

    # break_even = 10, buffer_pct = 0.10 (10%) -> 11
    assert buffered_target(10, 0.10) == 11


def test_input_type_validation():
    # Float money inputs must raise TypeError (Hard Rule #1: No float money)
    with pytest.raises(TypeError, match="must be integer paise"):
        contribution_per_unit(499.00, 220)  # type: ignore

    with pytest.raises(TypeError, match="must be integer paise"):
        break_even_units(500000.0, 27900)  # type: ignore

    with pytest.raises(TypeError, match="must be integer paise"):
        break_even_units(500000, 27900.0)  # type: ignore
