"""What-if: cancellation % (integer-only engine + simulate API)."""

import pytest

from app.engine.economics import fulfilled_after_cancellations, profit_curve, reservations_needed

REF = {"price_paise": 49_900, "variable_cost_paise": 22_000, "fixed_cost_paise": 500_000}


def test_cancellations_round_up():
    assert fulfilled_after_cancellations(60, 0) == 60
    assert fulfilled_after_cancellations(60, 10) == 54
    assert fulfilled_after_cancellations(61, 10) == 54  # 6.1 -> 7 cancel
    assert fulfilled_after_cancellations(0, 50) == 0


@pytest.mark.parametrize("bad", [-1, 101])
def test_cancellation_pct_bounds(bad):
    with pytest.raises(ValueError):
        fulfilled_after_cancellations(10, bad)


def test_cancellation_rejects_float():
    with pytest.raises(TypeError):
        fulfilled_after_cancellations(10, 10.0)


@pytest.mark.parametrize("target,pct", [(18, 0), (18, 10), (22, 10), (22, 25), (1, 50), (100, 33)])
def test_reservations_needed_is_minimal(target, pct):
    r = reservations_needed(target, pct)
    assert fulfilled_after_cancellations(r, pct) >= target
    assert r == 0 or fulfilled_after_cancellations(r - 1, pct) < target


def test_profit_curve_crosses_zero_at_break_even():
    curve = profit_curve(60, **REF, cancellation_pct=0, points=60)
    by_units = {p["reserved_units"]: p["net_contribution_paise"] for p in curve}
    assert by_units[17] < 0 <= by_units[18]
    assert by_units[60] == 1_174_000  # Rs 11,740
    assert all(isinstance(v, int) for p in curve for v in p.values())


def test_simulate_api_with_cancellations(client):
    data = client.post("/api/economics/simulate", json={**REF, "cancellation_pct": 10, "units_list": [60]}).json()
    assert data["break_even_units"] == 18
    assert data["buffered_target_units"] == 22
    assert data["reservations_for_break_even"] == 20  # 20 - ceil(2.0)=18
    assert data["reservations_for_target"] == 25      # 25 - ceil(2.5)=22
    assert data["stress_table"][0]["fulfilled_units"] == 54
    assert data["stress_table"][0]["net_after_cancellations_paise"] == 54 * 27_900 - 500_000
    assert data["curve"][0]["reserved_units"] == 0


def test_simulate_rejects_cancellation_over_90(client):
    assert client.post("/api/economics/simulate", json={**REF, "cancellation_pct": 95}).status_code == 422
