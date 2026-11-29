"""Merchant identity is required on every merchant endpoint (Hard Rule: ownership)."""

import pytest

from tests.conftest import M1, M2, make_campaign


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/api/campaigns"),
        ("get", "/api/campaigns/{cid}"),
        ("get", "/api/campaigns/{cid}/readiness"),
        ("get", "/api/campaigns/{cid}/reservations"),
        ("post", "/api/campaigns/{cid}/publish"),
        ("post", "/api/campaigns/{cid}/launch"),
        ("get", "/api/opportunities"),
        ("get", "/api/opportunities/signals?ids=1"),
    ],
)
def test_merchant_endpoints_reject_missing_identity(client, db_session, method, path):
    c = make_campaign(db_session)
    resp = getattr(client, method)(path.format(cid=c.id))
    assert resp.status_code == 401


def test_list_campaigns_only_returns_own(client, db_session):
    make_campaign(db_session, slug="mine")
    make_campaign(db_session, slug="theirs", merchant_id=2)
    resp = client.get("/api/campaigns", headers=M1)
    assert resp.status_code == 200
    assert [c["slug"] for c in resp.json()] == ["mine"]


def test_query_merchant_id_must_match_header(client, db_session):
    resp = client.get("/api/campaigns?merchant_id=2", headers=M1)
    assert resp.status_code == 403


def test_create_campaign_requires_identity(client):
    payload = {"merchant_id": 1, "title": "T", "item_name": "Tee", "target_price_paise": 49_900, "cost_price_paise": 22_000}
    assert client.post("/api/campaigns", json=payload, headers=M2).status_code == 403


def test_generate_opportunities_rejects_other_merchant(client):
    resp = client.post("/api/opportunities/generate", json={"merchant_id": 1}, headers=M2)
    assert resp.status_code == 403


def test_signals_hide_other_merchants_evidence(client):
    resp = client.get("/api/opportunities/signals?ids=1,2", headers=M1)
    assert resp.status_code == 200
    assert [s["id"] for s in resp.json()] == [1]
