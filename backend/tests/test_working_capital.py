"""Demo working-capital offer for the cash gate: engine rules, atomic/idempotent accept, ownership."""

import pytest

from app.config import settings
from app.engine.working_capital import loan_offer
from app.models.entities import WorkingCapitalFacility
from tests.conftest import M1, M2, make_campaign
from tests.test_auto_refund import add_res

HOODIE = dict(
    slug="winter-hoodie", title="Winter Hoodie", item_name="Fleece Hoodie",
    base_price_paise=119_900, target_price_paise=89_900, cost_price_paise=45_000,
    fixed_cost_paise=800_000, max_units=80,
)


def offer(**kw):
    base = dict(demand_passed=True, margin_passed=True, required_cash_paise=2_600_000,
                available_cash_paise=2_000_000, paid_units=40, price_paise=89_900)
    base.update(kw)
    return loan_offer(**base)


# --- engine ---------------------------------------------------------------

def test_offer_covers_exact_shortfall_within_pipeline_limit():
    o = offer()
    assert o.eligible and o.amount_paise == o.shortfall_paise == 600_000
    assert o.pipeline_paise == 40 * 89_900
    assert o.limit_paise == 40 * 89_900 * 3_500 // 10_000 == 1_258_600
    assert all(isinstance(v, int) for v in (o.amount_paise, o.limit_paise, o.pipeline_paise))


@pytest.mark.parametrize("kw,phrase", [
    (dict(required_cash_paise=1_000_000), "already passes"),
    (dict(margin_passed=False), "variable cost"),
    (dict(demand_passed=False), "paid bookings"),
    (dict(paid_units=0), "paid bookings"),
    (dict(required_cash_paise=4_000_000), "above the limit"),
])
def test_offer_refused_cases(kw, phrase):
    o = offer(**kw)
    assert not o.eligible and o.amount_paise == 0 and phrase in o.reason


def test_offer_rejects_float_money():
    with pytest.raises(TypeError):
        offer(price_paise=899.0)


# --- API ------------------------------------------------------------------

def hoodie(db):
    c = make_campaign(db, **HOODIE)
    add_res(db, c, 40)  # 40 paid >= target 22; cash needs ₹26,000 vs ₹20,000 budget
    return c


def test_readiness_carries_offer_and_accept_passes_cash_gate(client, db_session):
    c = hoodie(db_session)
    r = client.get(f"/api/campaigns/{c.id}/readiness", headers=M1).json()
    assert r["gates"]["cash"]["passed"] is False
    assert r["loan_offer"]["eligible"] is True and r["loan_offer"]["amount_paise"] == 600_000
    assert "not a credit decision" in r["loan_offer"]["disclaimer"]

    acc = client.post(f"/api/campaigns/{c.id}/loan-offer/accept", json={"amount_paise": 600_000}, headers=M1)
    assert acc.status_code == 200, acc.text
    assert acc.json()["action"] == "ACCEPTED" and acc.json()["credit_paise"] == 600_000

    r = client.get(f"/api/campaigns/{c.id}/readiness", headers=M1).json()
    assert r["gates"]["cash"]["passed"] is True and r["credit_paise"] == 600_000
    assert r["loan_offer"] is None and r["is_ready"] is True
    assert "working capital" in r["gates"]["cash"]["reason"]


def test_accept_is_idempotent(client, db_session):
    c = hoodie(db_session)
    url = f"/api/campaigns/{c.id}/loan-offer/accept"
    first = client.post(url, json={"amount_paise": 600_000}, headers=M1).json()
    again = client.post(url, json={"amount_paise": 600_000}, headers=M1)
    assert again.status_code == 200 and again.json()["action"] == "ALREADY_ACCEPTED"
    assert again.json()["facility_id"] == first["facility_id"]
    assert db_session.query(WorkingCapitalFacility).count() == 1
    db_session.refresh(c)
    assert c.approved_credit_paise == 600_000


def test_stale_amount_and_ineligible_are_rejected(client, db_session):
    c = hoodie(db_session)
    url = f"/api/campaigns/{c.id}/loan-offer/accept"
    assert client.post(url, json={"amount_paise": 900_000}, headers=M1).status_code == 409
    assert client.post(url, json={"amount_paise": -1}, headers=M1).status_code == 422

    thin = make_campaign(db_session, **{**HOODIE, "slug": "thin", "fixed_cost_paise": 1_500_000})
    add_res(db_session, thin, 5, start=100)  # demand not proven -> no offer
    r = client.post(f"/api/campaigns/{thin.id}/loan-offer/accept", json={"amount_paise": 100}, headers=M1)
    assert r.status_code == 409 and "paid bookings" in r.json()["detail"]
    assert db_session.query(WorkingCapitalFacility).count() == 0


def test_ownership_and_flag(client, db_session, monkeypatch):
    c = hoodie(db_session)
    assert client.get(f"/api/campaigns/{c.id}/loan-offer", headers=M2).status_code == 403
    assert client.get(f"/api/campaigns/{c.id}/loan-offer").status_code == 401
    assert client.post(f"/api/campaigns/{c.id}/loan-offer/accept", json={"amount_paise": 600_000},
                       headers=M2).status_code == 403
    monkeypatch.setattr(settings, "FEATURE_WORKING_CAPITAL", False)
    assert client.get(f"/api/campaigns/{c.id}/loan-offer", headers=M1).status_code == 400
    assert client.get(f"/api/campaigns/{c.id}/readiness", headers=M1).json()["loan_offer"] is None


def test_storefront_never_shows_credit(client, db_session):
    c = hoodie(db_session)
    client.post(f"/api/campaigns/{c.id}/loan-offer/accept", json={"amount_paise": 600_000}, headers=M1)
    text_ = str(client.get(f"/public/campaigns/{c.slug}").json())
    for secret in ("credit", "loan", "600000", "budget"):
        assert secret not in text_
