"""Each failed launch gate carries a deterministic fix suggestion."""

from app.engine.readiness import evaluate_readiness, format_rupees
from tests.conftest import M1, make_campaign

MERCHANT = {"capacity_per_day": 50, "budget_paise": 2_000_000}


def _campaign(**kw):
    base = dict(target_price_paise=49_900, cost_price_paise=22_000, fixed_cost_paise=500_000,
                costs_verified=True, production_days=1, min_units=18)
    base.update(kw)
    return base


def _paid(units):
    return [{"status": "CONFIRMED", "units_reserved": units}]


def test_format_rupees():
    assert format_rupees(500_000) == "₹5,000"
    assert format_rupees(27_950) == "₹279.50"
    assert format_rupees(-500_000) == "-₹5,000"


def test_capacity_fix_reference_case_60_vs_50():
    r = evaluate_readiness(_campaign(), _paid(60), MERCHANT)
    cap = r.gates["capacity"]
    assert not cap.passed
    assert cap.details["suggested_production_days"] == 2
    assert cap.details["overflow_units"] == 10
    assert cap.fix.startswith("60 reserved but capacity is 50 by the deadline. Extend the deadline by 1 day(s)")


def test_capacity_fix_multi_day_ceiling():
    r = evaluate_readiness(_campaign(), _paid(160), {**MERCHANT, "budget_paise": 10_000_000})
    assert r.gates["capacity"].details["suggested_production_days"] == 4  # ceil(110/50)=3 extra


def test_extending_deadline_clears_capacity_and_launch_is_ready():
    r = evaluate_readiness(_campaign(production_days=2), _paid(60), MERCHANT)
    assert r.is_ready
    assert r.projected_margin_paise == 1_174_000  # 60 * 27,900 - 5,00,000 = ₹11,740


def test_demand_fix_counts_missing_units():
    r = evaluate_readiness(_campaign(), _paid(15), MERCHANT)
    d = r.gates["demand"]
    assert d.details["missing_units"] == 7  # target 22
    assert "15 paid of 22 needed" in d.fix


def test_cash_fix_suggests_affordable_cap():
    r = evaluate_readiness(_campaign(), _paid(30), {**MERCHANT, "budget_paise": 1_000_000})
    cash = r.gates["cash"]
    assert not cash.passed
    assert cash.details["suggested_max_units"] == 22  # (10,000 - 5,000) // 220
    assert "short by ₹1,600" in cash.fix


def test_margin_and_costs_fixes_present():
    r = evaluate_readiness(_campaign(target_price_paise=20_000, costs_verified=False), _paid(0), MERCHANT)
    assert "Raise the price above ₹220" in r.gates["positive_margin"].fix
    assert r.gates["costs_verified"].fix


def test_passed_gates_have_no_fix():
    r = evaluate_readiness(_campaign(), _paid(30), MERCHANT)
    assert all(g.fix is None for g in r.gates.values() if g.passed)


def test_readiness_endpoint_returns_fix(client, db_session):
    c = make_campaign(db_session)
    gates = client.get(f"/api/campaigns/{c.id}/readiness", headers=M1).json()["gates"]
    assert gates["demand"]["passed"] is False
    assert "0 paid of 22 needed" in gates["demand"]["fix"]
