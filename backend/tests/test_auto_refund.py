"""Deadline auto-refund ("zero-risk guarantee"): engine decision, atomic/idempotent refunds, storefront badge."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, inspect, text

from app.config import settings
from app.database import ensure_schema
from app.engine.expiry import decide_expiry, plan_refunds, refund_event_id
from app.models.entities import PaymentEvent, Reservation
from tests.conftest import M1, M2, make_campaign

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


def add_res(db, campaign, n, *, units=1, status="CONFIRMED", token=5_000, start=0):
    for i in range(start, start + n):
        db.add(Reservation(
            campaign_id=campaign.id, merchant_id=campaign.merchant_id,
            customer_name=f"Student {i}", customer_phone=f"98{i:08d}",
            units_reserved=units, deposit_paid_paise=token * units,
            idempotency_key=f"k-{campaign.id}-{i}", voucher_code=f"V-{campaign.id}-{i}", status=status,
        ))
    campaign.reserved_units += n * units
    db.commit()


# --- engine ---------------------------------------------------------------

def test_decision_before_and_after_deadline():
    before = decide_expiry("VALIDATING", NOW + timedelta(hours=1), NOW, gate_ready=False)
    assert (before.deadline_reached, before.refund) == (False, False)
    after = decide_expiry("VALIDATING", NOW - timedelta(seconds=1), NOW, gate_ready=False)
    assert (after.deadline_reached, after.refund) == (True, True)


def test_no_refund_when_gate_passes_or_campaign_launched():
    assert not decide_expiry("READY", NOW, NOW, gate_ready=True).refund
    for state in ("APPROVED", "IN_PRODUCTION", "FULFILLED", "DRAFT", "EXPIRED_REFUNDED"):
        assert not decide_expiry(state, NOW - timedelta(days=1), NOW, gate_ready=False).refund


def test_naive_deadline_is_utc_and_simulate_needs_no_deadline():
    assert decide_expiry("VALIDATING", datetime(2026, 12, 1, 11, 0), NOW, gate_ready=False).refund
    assert decide_expiry("VALIDATING", None, NOW, gate_ready=False, simulate_deadline=True).refund
    assert not decide_expiry("VALIDATING", None, NOW, gate_ready=False).refund


def test_refund_plan_refunds_exact_tokens_and_releases_holds():
    plan = plan_refunds([
        {"id": 1, "status": "CONFIRMED", "deposit_paid_paise": 10_000},
        {"id": 2, "status": "PENDING_PAYMENT", "deposit_paid_paise": 5_000},
        {"id": 3, "status": "CANCELLED", "deposit_paid_paise": 5_000},
        {"id": 4, "status": "CONFIRMED", "deposit_paid_paise": 5_000},
    ])
    assert [(line.reservation_id, line.amount_paise) for line in plan.lines] == [(1, 10_000), (4, 5_000)]
    assert plan.total_paise == 15_000 and isinstance(plan.total_paise, int)
    assert plan.released_hold_ids == [2]
    assert refund_event_id(7) == "refund:7"


# --- API ------------------------------------------------------------------

def test_simulated_deadline_refunds_every_paid_token_once(client, db_session):
    c = make_campaign(db_session)
    add_res(db_session, c, 10)                      # 10 paid < target 22 -> gate fails
    add_res(db_session, c, 1, units=2, start=10)    # group of 2, ₹100 token
    add_res(db_session, c, 3, status="PENDING_PAYMENT", start=20)

    r = client.post(f"/api/campaigns/{c.id}/evaluate-expiry", json={"simulate_deadline": True}, headers=M1)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["action"] == "REFUNDED" and body["state"] == "EXPIRED_REFUNDED"
    assert body["refunded_reservations"] == 11
    assert body["refunded_paise"] == 10 * 5_000 + 10_000
    assert body["released_holds"] == 3 and body["payments"] == "MOCK"

    events = db_session.query(PaymentEvent).filter(PaymentEvent.status == "REFUNDED").all()
    assert len(events) == 11 and all(e.event_id.startswith("refund:") for e in events)
    db_session.refresh(c)
    assert c.reserved_units == 0

    again = client.post(f"/api/campaigns/{c.id}/evaluate-expiry", json={"simulate_deadline": True}, headers=M1)
    assert again.json()["action"] == "ALREADY_REFUNDED"
    assert again.json()["refunded_paise"] == body["refunded_paise"]
    assert db_session.query(PaymentEvent).filter(PaymentEvent.status == "REFUNDED").count() == 11


def test_no_refund_before_deadline_or_when_gate_passes(client, db_session):
    c = make_campaign(db_session, ends_at=datetime.now(timezone.utc) + timedelta(days=2))
    add_res(db_session, c, 5)
    r = client.post(f"/api/campaigns/{c.id}/evaluate-expiry", json={}, headers=M1).json()
    assert r["action"] == "NONE" and r["state"] == "VALIDATING"

    ok = make_campaign(db_session, slug="ok-tees")
    add_res(db_session, ok, 30)  # 30 paid >= 22, within capacity 50 -> gate passes
    r = client.post(f"/api/campaigns/{ok.id}/evaluate-expiry", json={"simulate_deadline": True}, headers=M1).json()
    assert r["action"] == "NONE" and r["refunded_paise"] == 0


def test_expiry_runs_by_itself_once_the_deadline_passes(client, db_session):
    c = make_campaign(db_session, ends_at=datetime.now(timezone.utc) - timedelta(minutes=1))
    add_res(db_session, c, 4)
    r = client.get(f"/api/campaigns/{c.id}/readiness", headers=M1)
    assert r.status_code == 200 and r.json()["state"] == "EXPIRED_REFUNDED"
    assert all(x.status == "REFUNDED" for x in db_session.query(Reservation).all())


def test_ownership_flag_and_mock_guard(client, db_session, monkeypatch):
    c = make_campaign(db_session)
    url = f"/api/campaigns/{c.id}/evaluate-expiry"
    assert client.post(url, json={"simulate_deadline": True}, headers=M2).status_code == 403
    assert client.post(url, json={"simulate_deadline": True}).status_code == 401
    monkeypatch.setattr(settings, "ENV", "production")
    assert client.post(url, json={"simulate_deadline": True}, headers=M1).status_code == 403
    monkeypatch.setattr(settings, "ENV", "MOCK")
    monkeypatch.setattr(settings, "FEATURE_AUTO_REFUND", False)
    assert client.post(url, json={"simulate_deadline": True}, headers=M1).status_code == 400


# --- storefront ------------------------------------------------------------

def test_storefront_guarantee_shows_counts_only(client, db_session):
    c = make_campaign(db_session, ends_at=datetime.now(timezone.utc) + timedelta(days=3))
    add_res(db_session, c, 7)
    data = client.get(f"/public/campaigns/{c.slug}").json()
    g = data["guarantee"]
    assert g == {**g, "target_units": 22, "paid_units": 7, "token_paise": 5_000, "refunded": False}
    text_ = str(data)
    for secret in ("cost_price", "fixed_cost", "margin", "Student 0", "9800000000"):
        assert secret not in text_


def test_storefront_closes_after_refund(client, db_session):
    c = make_campaign(db_session)
    add_res(db_session, c, 3)
    client.post(f"/api/campaigns/{c.id}/evaluate-expiry", json={"simulate_deadline": True}, headers=M1)
    data = client.get(f"/public/campaigns/{c.slug}").json()
    assert data["is_active"] is False and data["guarantee"]["refunded"] is True
    r = client.post(f"/public/campaigns/{c.slug}/reservations", json={
        "customer_name": "Late", "customer_phone": "9876543210", "consent": True,
        "idempotency_key": "late-1", "size": "M", "quantity": 1,
    })
    assert r.status_code == 409 and "closed" in r.json()["detail"]


def test_bookings_close_at_the_deadline_even_if_gate_passes(client, db_session):
    c = make_campaign(db_session, ends_at=datetime.now(timezone.utc) - timedelta(minutes=1))
    add_res(db_session, c, 30)
    assert client.get(f"/public/campaigns/{c.slug}").json()["is_active"] is False
    r = client.post(f"/public/campaigns/{c.slug}/reservations", json={
        "customer_name": "Late", "customer_phone": "9876543210", "consent": True,
        "idempotency_key": "late-2", "size": "M", "quantity": 1,
    })
    assert r.status_code == 409


# --- schema upgrade ----------------------------------------------------------

def test_ensure_schema_adds_new_columns_to_an_old_database(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE reservations (id INTEGER PRIMARY KEY, campaign_id INTEGER)"))
    try:
        ensure_schema(eng)
        cols = {c["name"] for c in inspect(eng).get_columns("reservations")}
        assert "refunded_at" in cols and "paid_at" in cols
        ensure_schema(eng)  # idempotent
    finally:
        eng.dispose()
