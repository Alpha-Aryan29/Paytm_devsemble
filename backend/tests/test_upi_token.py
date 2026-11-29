"""UPI advance token (mock): unpaid reservations hold spots but never count as demand."""

from app.models.entities import PaymentEvent, Reservation
from tests.conftest import M1, make_campaign


def _create(client, slug="fest-tees", key="k1", units=2, size="M"):
    return client.post(
        f"/public/campaigns/{slug}/reservations",
        json={"customer_name": "Riya", "customer_phone": "9000000001", "units": units, "size": size,
              "idempotency_key": key, "consent": True},
    )


def _pay(client, code, event_id, slug="fest-tees"):
    return client.post(f"/public/campaigns/{slug}/reservations/{code}/pay", json={"event_id": event_id})


def _readiness(client, cid):
    return client.get(f"/api/campaigns/{cid}/readiness", headers=M1).json()


def test_new_reservation_is_pending_and_holds_spots(client, db_session):
    c = make_campaign(db_session)
    body = _create(client).json()
    assert body["status"] == "PENDING_PAYMENT"
    assert body["is_paid"] is False
    assert body["deposit_paid_paise"] == 10_000          # 2 x ₹50 token
    assert body["sizes"] == {"M": 2}
    assert body["upi_uri"].startswith("upi://pay?pa=demo.not.real@mock")
    assert "am=100.00" in body["upi_uri"]
    db_session.refresh(c)
    assert c.reserved_units == 2                          # spots held
    assert db_session.query(PaymentEvent).count() == 0    # nothing paid yet


def test_gate_counts_only_paid_units(client, db_session):
    c = make_campaign(db_session)
    code = _create(client).json()["voucher_code"]
    r = _readiness(client, c.id)
    assert r["confirmed_units"] == 0
    assert r["pending_units"] == 2

    paid = _pay(client, code, "evt-1").json()
    assert paid["status"] == "CONFIRMED" and paid["is_paid"] and paid["upi_uri"] is None
    r = _readiness(client, c.id)
    assert r["confirmed_units"] == 2
    assert r["pending_units"] == 0


def test_duplicate_payment_event_does_not_double_count(client, db_session):
    c = make_campaign(db_session)
    code = _create(client).json()["voucher_code"]
    assert _pay(client, code, "evt-dup").status_code == 200
    assert _pay(client, code, "evt-dup").status_code == 200       # same event replayed
    assert _pay(client, code, "evt-other").status_code == 200     # a second, different event
    assert db_session.query(PaymentEvent).count() == 1            # already-paid -> no new event
    assert _readiness(client, c.id)["confirmed_units"] == 2


def test_mock_event_endpoint_confirms_only_exact_token_amount(client, db_session):
    make_campaign(db_session)
    rid = _create(client).json()["reservation_id"]
    base = {"merchant_id": 1, "reservation_id": rid, "status": "SUCCESS"}

    short = client.post("/api/payments/mock-event", json={**base, "event_id": "e-short", "amount_paise": 5_000}, headers=M1)
    assert short.status_code == 200
    assert db_session.get(Reservation, rid).status == "PENDING_PAYMENT"

    ok = client.post("/api/payments/mock-event", json={**base, "event_id": "e-ok", "amount_paise": 10_000}, headers=M1)
    assert ok.status_code == 200
    db_session.expire_all()
    assert db_session.get(Reservation, rid).status == "CONFIRMED"


def test_failed_payment_event_keeps_reservation_unpaid(client, db_session):
    make_campaign(db_session)
    rid = _create(client).json()["reservation_id"]
    client.post("/api/payments/mock-event", headers=M1, json={
        "merchant_id": 1, "reservation_id": rid, "status": "FAILED", "event_id": "e-fail", "amount_paise": 10_000})
    assert db_session.get(Reservation, rid).status == "PENDING_PAYMENT"


def test_pay_unknown_or_cancelled_reservation(client, db_session):
    c = make_campaign(db_session)
    assert _pay(client, "VOUCH-NOPE", "e1").status_code == 404
    body = _create(client).json()
    client.post(f"/api/campaigns/{c.id}/reservations/{body['reservation_id']}/cancel", headers=M1)
    assert _pay(client, body["voucher_code"], "e2").status_code == 409


def test_pay_requires_matching_campaign(client, db_session):
    make_campaign(db_session)
    make_campaign(db_session, slug="other")
    code = _create(client).json()["voucher_code"]
    assert _pay(client, code, "e1", slug="other").status_code == 404


def test_cancelling_pending_reservation_frees_spots(client, db_session):
    c = make_campaign(db_session)
    rid = _create(client).json()["reservation_id"]
    client.post(f"/api/campaigns/{c.id}/reservations/{rid}/cancel", headers=M1)
    db_session.refresh(c)
    assert c.reserved_units == 0


def test_public_responses_never_leak_costs_or_other_customers(client, db_session):
    make_campaign(db_session)
    first = _create(client, key="first-customer").json()
    second = _create(client, key="second-customer").json()
    public = client.get("/public/campaigns/fest-tees").json()

    for payload in (public, second):
        text = str(payload)
        for field in ("cost_price", "fixed_cost", "margin", "contribution", "budget"):
            assert field not in text
    # A customer's response describes only their own reservation.
    assert first["voucher_code"] not in str(second)
    assert "first-customer" not in str(second)
    assert "9000000001" not in str(public)
    assert public["merchant_name"] == "Sharma Print Studio"


def test_invalid_size_rejected(client, db_session):
    make_campaign(db_session)
    assert _create(client, size="XXXL").status_code == 422
