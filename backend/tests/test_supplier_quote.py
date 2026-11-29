"""Supplier quote notification: engine maths, simulate -> approve/reject, atomic + idempotent, guards."""

import pytest

from app.config import settings
from app.engine.supplier_quote import demo_supplier_rate, evaluate_quote
from app.models.entities import SupplierQuote
from tests.conftest import M1, M2, make_campaign
from tests.test_auto_refund import add_res


# --- engine ---------------------------------------------------------------

def test_bulk_rate_tiers_round_down_to_rupee():
    assert demo_supplier_rate(60, 22_000) == 20_900   # 5% off, ₹209
    assert demo_supplier_rate(30, 22_000) == 21_300   # 3% off ₹213.40 -> ₹213
    assert demo_supplier_rate(10, 22_000) == 22_000   # no discount
    with pytest.raises(TypeError):
        demo_supplier_rate(60, 220.0)


def test_reference_demo_quote_profit():
    e = evaluate_quote(units=60, price_paise=49_900, unit_quote_paise=20_900,
                       planned_unit_cost_paise=22_000, fixed_cost_paise=500_000)
    assert e.quote_total_paise == 1_254_000
    assert e.profit_paise == 1_240_000 and e.planned_profit_paise == 1_174_000  # ₹12,400 vs ₹11,740
    assert e.profit_change_paise == 66_000 and e.approvable and "Better than planned" in e.verdict
    assert e.margin_bps == 1_240_000 * 10_000 // (60 * 49_900)


def test_loss_making_quote_is_not_approvable():
    e = evaluate_quote(units=10, price_paise=49_900, unit_quote_paise=45_000,
                       planned_unit_cost_paise=22_000, fixed_cost_paise=500_000)
    assert e.profit_paise < 0 and not e.approvable and "loses money" in e.verdict


# --- API -------------------------------------------------------------------

def launched(client, db):
    c = make_campaign(db, max_units=80)
    add_res(db, c, 30)  # 30 paid >= target 22, within capacity 50
    r = client.post(f"/api/campaigns/{c.id}/launch", headers=M1)
    assert r.status_code == 200, r.text
    return c


def test_no_quote_before_launch(client, db_session):
    c = make_campaign(db_session)
    assert client.post(f"/api/campaigns/{c.id}/supplier-quote/simulate", headers=M1).status_code == 409


def test_simulate_then_approve(client, db_session):
    c = launched(client, db_session)
    base = f"/api/campaigns/{c.id}/supplier-quote"
    assert client.get(base, headers=M1).json() is None

    q = client.post(f"{base}/simulate", headers=M1).json()
    assert q["status"] == "PENDING" and q["units"] == 30 and q["unit_quote_paise"] == 21_300
    assert q["profit_paise"] == 30 * 49_900 - 30 * 21_300 - 500_000 and q["approvable"] is True
    assert q["payments"] == "MOCK"
    # a second simulate while pending returns the same quote (no duplicate notification)
    assert client.post(f"{base}/simulate", headers=M1).json()["id"] == q["id"]

    a = client.post(f"{base}/{q['id']}/decision", json={"approve": True}, headers=M1)
    assert a.status_code == 200 and a.json()["status"] == "APPROVED" and a.json()["decided_at"]
    again = client.post(f"{base}/{q['id']}/decision", json={"approve": True}, headers=M1)
    assert again.status_code == 200  # idempotent
    assert client.post(f"{base}/{q['id']}/decision", json={"approve": False}, headers=M1).status_code == 409
    assert client.get(base, headers=M1).json()["status"] == "APPROVED"
    assert db_session.query(SupplierQuote).count() == 1


def test_reject_then_requote_is_cheaper(client, db_session):
    c = launched(client, db_session)
    base = f"/api/campaigns/{c.id}/supplier-quote"
    q1 = client.post(f"{base}/simulate", headers=M1).json()
    assert client.post(f"{base}/{q1['id']}/decision", json={"approve": False}, headers=M1).json()["status"] == "REJECTED"
    q2 = client.post(f"{base}/simulate", headers=M1).json()
    assert q2["id"] != q1["id"] and q2["unit_quote_paise"] == q1["unit_quote_paise"] - 100


def test_loss_making_quote_cannot_be_approved(client, db_session):
    c = launched(client, db_session)
    q = SupplierQuote(campaign_id=c.id, merchant_id=1, supplier_name="X", units=30, unit_quote_paise=49_000,
                      quote_total_paise=30 * 49_000, profit_paise=0, planned_profit_paise=0, status="PENDING")
    db_session.add(q)
    db_session.commit()
    r = client.post(f"/api/campaigns/{c.id}/supplier-quote/{q.id}/decision", json={"approve": True}, headers=M1)
    assert r.status_code == 409 and "loses money" in r.json()["detail"]


def test_ownership_mock_guard_and_flag(client, db_session, monkeypatch):
    c = launched(client, db_session)
    base = f"/api/campaigns/{c.id}/supplier-quote"
    assert client.post(f"{base}/simulate", headers=M2).status_code == 403
    assert client.get(base).status_code == 401
    monkeypatch.setattr(settings, "ENV", "production")
    assert client.post(f"{base}/simulate", headers=M1).status_code == 403
    monkeypatch.setattr(settings, "ENV", "MOCK")
    monkeypatch.setattr(settings, "FEATURE_SUPPLIER_QUOTE", False)
    assert client.get(base, headers=M1).status_code == 400


def test_public_storefront_never_shows_supplier_rates(client, db_session):
    c = launched(client, db_session)
    client.post(f"/api/campaigns/{c.id}/supplier-quote/simulate", headers=M1)
    text_ = str(client.get(f"/public/campaigns/{c.slug}").json())
    for secret in ("supplier", "21300", "quote", "profit"):
        assert secret not in text_.lower()
