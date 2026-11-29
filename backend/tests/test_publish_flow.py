"""Publish makes a draft live for demand validation without needing demand first."""

import pytest

from tests.conftest import M1, make_campaign


def _reserve(client, slug, key, units=1, pay=True):
    """Reserve and (by default) pay the mock advance token so the units count as demand."""
    resp = client.post(
        f"/public/campaigns/{slug}/reservations",
        json={"customer_name": "S", "customer_phone": "9", "units": units, "idempotency_key": key, "consent": True},
    )
    if pay and resp.status_code == 201:
        code = resp.json()["voucher_code"]
        paid = client.post(f"/public/campaigns/{slug}/reservations/{code}/pay", json={"event_id": f"evt-{key}"})
        assert paid.status_code == 200 and paid.json()["is_paid"]
    return resp


def test_publish_draft_with_zero_reservations_goes_live(client, db_session):
    c = make_campaign(db_session, state="DRAFT", slug="new-draft")
    assert client.get("/public/campaigns/new-draft").status_code == 404

    resp = client.post(f"/api/campaigns/{c.id}/publish", headers=M1)
    assert resp.status_code == 200
    assert resp.json()["state"] == "VALIDATING"

    public = client.get("/public/campaigns/new-draft")
    assert public.status_code == 200
    assert public.json()["is_active"] is True
    assert _reserve(client, "new-draft", "k1").status_code == 201


def test_publish_moves_to_ready_when_all_gates_pass(client, db_session):
    c = make_campaign(db_session, state="VALIDATING", slug="enough")
    # Reference numbers: break-even 18, 20% buffer -> 22 confirmed units needed.
    assert _reserve(client, "enough", "bulk", units=10).status_code == 201
    assert _reserve(client, "enough", "bulk2", units=10).status_code == 201
    assert client.post(f"/api/campaigns/{c.id}/publish", headers=M1).json()["state"] == "VALIDATING"
    assert _reserve(client, "enough", "bulk3", units=2).status_code == 201
    assert client.post(f"/api/campaigns/{c.id}/publish", headers=M1).json()["state"] == "READY"


def test_launch_from_published_validating_campaign(client, db_session):
    """Publish -> collect 22 paid units -> launch straight from VALIDATING."""
    c = make_campaign(db_session, state="DRAFT", slug="pub-then-launch")
    client.post(f"/api/campaigns/{c.id}/publish", headers=M1)
    db_session.refresh(c)
    assert c.state == "VALIDATING"
    assert _reserve(client, "pub-then-launch", "a", units=10).status_code == 201
    assert _reserve(client, "pub-then-launch", "b", units=10).status_code == 201
    assert _reserve(client, "pub-then-launch", "c", units=2).status_code == 201
    resp = client.post(f"/api/campaigns/{c.id}/launch", headers=M1)
    assert resp.status_code == 200, resp.json()
    assert resp.json()["campaign"]["state"] == "APPROVED"


def test_publish_is_idempotent(client, db_session):
    c = make_campaign(db_session, state="DRAFT", slug="twice")
    assert client.post(f"/api/campaigns/{c.id}/publish", headers=M1).status_code == 200
    assert client.post(f"/api/campaigns/{c.id}/publish", headers=M1).json()["state"] == "VALIDATING"


def test_publish_blocked_for_loss_making_price(client, db_session):
    c = make_campaign(db_session, state="DRAFT", slug="loss", target_price_paise=20_000, cost_price_paise=22_000)
    resp = client.post(f"/api/campaigns/{c.id}/publish", headers=M1)
    assert resp.status_code == 400
    db_session.refresh(c)
    assert c.state == "DRAFT"


@pytest.mark.parametrize("state", ["CANCELLED", "FULFILLED", "IN_PRODUCTION"])
def test_publish_rejected_for_closed_states(client, db_session, state):
    c = make_campaign(db_session, state=state, slug=f"closed-{state.lower()}")
    assert client.post(f"/api/campaigns/{c.id}/publish", headers=M1).status_code == 409


def test_simulate_respects_zero_buffer(client):
    body = {"price_paise": 49_900, "variable_cost_paise": 22_000, "fixed_cost_paise": 500_000}
    zero = client.post("/api/economics/simulate", json={**body, "buffer_pct": 0}).json()
    default = client.post("/api/economics/simulate", json=body).json()
    assert zero["contribution_paise"] == 27_900
    assert zero["break_even_units"] == 18
    assert zero["buffered_target_units"] == 18
    assert default["buffered_target_units"] == 22
