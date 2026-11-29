"""Bulk / group orders: many named, sized units in one atomic reservation."""

from app.config import settings
from app.models.entities import Reservation
from tests.conftest import make_campaign


def _group(client, items, key="g1", slug="fest-tees"):
    return client.post(
        f"/public/campaigns/{slug}/reservations",
        json={"customer_name": "Aman (class rep)", "customer_phone": "9000000002", "items": items,
              "idempotency_key": key, "consent": True},
    )


ROWS = [{"name": "Aman", "size": "L"}, {"name": "Priya", "size": "s"}, {"name": "Rahul", "size": "M"},
        {"name": "Sneha", "size": "M"}, {"name": " Karan ", "size": "XL"}]


def test_group_order_claims_all_units_with_size_breakdown(client, db_session):
    c = make_campaign(db_session)
    body = _group(client, ROWS).json()
    assert body["units_reserved"] == 5
    assert body["sizes"] == {"S": 1, "M": 2, "L": 1, "XL": 1}
    assert body["deposit_paid_paise"] == 25_000
    row = db_session.get(Reservation, body["reservation_id"])
    assert row.line_items[4] == {"name": "Karan", "size": "XL"}
    db_session.refresh(c)
    assert c.reserved_units == 5


def test_group_order_over_remaining_spots_is_rejected_entirely(client, db_session):
    c = make_campaign(db_session, max_units=50, reserved_units=47)
    resp = _group(client, ROWS)
    assert resp.status_code == 409
    assert "Only 3 spot(s)" in resp.json()["detail"]
    db_session.refresh(c)
    assert c.reserved_units == 47                      # nothing partially claimed
    assert db_session.query(Reservation).count() == 0


def test_group_order_bigger_than_single_order_limit(client, db_session):
    make_campaign(db_session, max_units=80)
    rows = [{"name": f"Student {i}", "size": "M"} for i in range(25)]
    assert _group(client, rows).json()["units_reserved"] == 25


def test_group_order_validation(client, db_session):
    make_campaign(db_session)
    assert _group(client, [{"name": "", "size": "M"}]).status_code == 422
    assert _group(client, [{"name": "A", "size": "XXXL"}], key="g2").status_code == 422
    assert _group(client, [{"name": f"S{i}", "size": "M"} for i in range(101)], key="g3").status_code == 422


def test_group_order_idempotent(client, db_session):
    c = make_campaign(db_session)
    a = _group(client, ROWS).json()
    b = _group(client, ROWS).json()
    assert a["reservation_id"] == b["reservation_id"]
    db_session.refresh(c)
    assert c.reserved_units == 5


def test_group_orders_switchable_by_flag(client, db_session, monkeypatch):
    make_campaign(db_session)
    monkeypatch.setattr(settings, "FEATURE_BULK_ORDER", False)
    assert _group(client, ROWS).status_code == 400
