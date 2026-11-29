import asyncio
import os
import tempfile
import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.models.entities import (
    Campaign,
    DemandSignal,
    LaunchPlan,
    Merchant,
    Opportunity,
    PaymentEvent,
    Reservation,
    hash_password,
)


@pytest.fixture
def db_session():
    tmp_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp_path = tmp_file.name
    tmp_file.close()

    engine = create_engine(
        f"sqlite:///{tmp_path}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine)
    session = TestingSession()

    # Seed Merchant A (Sharma Print Studio)
    merchant_a = Merchant(
        id=1,
        name="Sharma Print Studio",
        email="sharma@printstudio.com",
        hashed_password=hash_password("pass123"),
        capabilities=["printer", "design_skill", "screen_printing"],
        capacity_per_day=50,
        budget_paise=2000000,
    )
    # Seed Merchant B (Other Studio)
    merchant_b = Merchant(
        id=2,
        name="Other Studio",
        email="other@studio.com",
        hashed_password=hash_password("pass456"),
        capabilities=["printer"],
        capacity_per_day=30,
        budget_paise=1000000,
    )
    session.add_all([merchant_a, merchant_b])
    session.commit()

    # Seed a sample Opportunity for Merchant A
    opp = Opportunity(
        id=10,
        merchant_id=1,
        title="Fest Custom T-Shirts",
        product_category="t_shirt",
        demand_summary="18 enquiries for college fest",
        estimated_units=500,
        evidence_signal_ids=[1, 2],
        confidence_score=90,
    )
    session.add(opp)
    session.commit()

    try:
        yield session
    finally:
        session.close()
        session.get_bind().dispose()  # release SQLite file handle (required on Windows)
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)


@pytest.fixture
def client(db_session):
    engine = db_session.get_bind()
    TestingSession = sessionmaker(bind=engine)

    def override_get_db():
        s = TestingSession()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_get_db
    test_client = TestClient(app)
    try:
        yield test_client
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# 1. POST /api/campaigns (Draft Creation with AI Copy & SKU)
# ---------------------------------------------------------------------------

def test_create_campaign_draft(client, db_session):
    payload = {
        "merchant_id": 1,
        "opportunity_id": 10,
        "title": "College Fest T-Shirt Flash Offer",
        "item_name": "Fest Bio-Wash Tee",
        "target_price_paise": 49900,  # ₹499
        "cost_price_paise": 22000,    # ₹220
        "fixed_cost_paise": 500000,   # ₹5,000
        "voucher_deposit_paise": 5000,# ₹50
        "min_units": 18,
        "max_units": 50,
    }

    res = client.post("/api/campaigns", json=payload, headers={"X-Merchant-Id": "1"})
    assert res.status_code == 201
    data = res.json()

    assert data["merchant_id"] == 1
    assert data["version"] == 1
    assert data["state"] == "DRAFT"
    assert data["target_price_paise"] == 49900
    assert data["cost_price_paise"] == 22000
    assert data["fixed_cost_paise"] == 500000
    # AI generated copy fields
    assert data["sku"] is not None and len(data["sku"]) > 0
    assert data["description"] is not None
    assert data["marketing_copy"] is not None
    assert data["terms"] is not None
    assert "slug" in data


# ---------------------------------------------------------------------------
# 2. GET /api/campaigns/{id}/readiness
# ---------------------------------------------------------------------------

def test_get_campaign_readiness(client, db_session):
    # Create draft
    draft_payload = {
        "merchant_id": 1,
        "title": "Campaign 1",
        "item_name": "T-Shirt",
        "target_price_paise": 49900,
        "cost_price_paise": 22000,
        "fixed_cost_paise": 500000,
        "costs_verified": True,
    }
    c_res = client.post("/api/campaigns", json=draft_payload, headers={"X-Merchant-Id": "1"})
    campaign_id = c_res.json()["id"]

    res = client.get(f"/api/campaigns/{campaign_id}/readiness", headers={"X-Merchant-Id": "1"})
    assert res.status_code == 200
    data = res.json()

    assert data["campaign_id"] == campaign_id
    assert data["state"] == "DRAFT"
    assert "gates" in data
    assert "positive_margin" in data["gates"]
    assert "demand" in data["gates"]
    assert "cash" in data["gates"]
    assert "capacity" in data["gates"]
    assert "costs_verified" in data["gates"]
    assert data["break_even_units"] == 18
    assert data["buffered_target_units"] == 22


# ---------------------------------------------------------------------------
# 3. POST /api/campaigns/{id}/launch (Transactional + Snapshot)
# ---------------------------------------------------------------------------

def test_launch_campaign_rechecks_gates_and_creates_snapshot(client, db_session):
    # Setup campaign
    draft_payload = {
        "merchant_id": 1,
        "title": "Campaign Ready",
        "item_name": "T-Shirt",
        "target_price_paise": 49900,
        "cost_price_paise": 22000,
        "fixed_cost_paise": 500000,
        "costs_verified": True,
        "max_units": 50,
    }
    c_res = client.post("/api/campaigns", json=draft_payload, headers={"X-Merchant-Id": "1"})
    c_id = c_res.json()["id"]

    # Attempt launch with 0 reservations: demand gate fails!
    fail_res = client.post(f"/api/campaigns/{c_id}/launch", headers={"X-Merchant-Id": "1"})
    assert fail_res.status_code == 400
    assert "Failing gates" in fail_res.json()["detail"]

    # Now add 25 confirmed reservations so all 5 gates pass
    resv = Reservation(
        campaign_id=c_id,
        merchant_id=1,
        customer_name="Fest Lead",
        customer_phone="9999999999",
        units_reserved=25,
        deposit_paid_paise=125000,
        idempotency_key="seed-res-launch",
        voucher_code="VOUCH-LAUNCH-1",
        status="CONFIRMED",
    )
    db_session.add(resv)
    campaign = db_session.query(Campaign).filter_by(id=c_id).first()
    campaign.reserved_units = 25
    db_session.commit()

    # Re-launch: all gates pass!
    launch_res = client.post(f"/api/campaigns/{c_id}/launch", headers={"X-Merchant-Id": "1"})
    assert launch_res.status_code == 200
    launch_data = launch_res.json()

    # Verify campaign state transitioned to APPROVED
    assert launch_data["campaign"]["state"] == "APPROVED"
    assert launch_data["campaign"]["approved_version"] == 1

    # Verify LaunchPlan snapshot
    lp = launch_data["launch_plan"]
    assert lp["is_approved"] is True
    assert lp["unit_cost_paise_snapshot"] == 22000
    assert lp["capacity_snapshot"] == 50
    assert lp["break_even_units"] == 18
    assert lp["readiness_score"] == 100


# ---------------------------------------------------------------------------
# 4. Public GET /public/campaigns/{slug} (Storefront Privacy - Rule #4)
# ---------------------------------------------------------------------------

def test_public_campaign_endpoint_protects_costs_and_margins(client, db_session):
    campaign = Campaign(
        merchant_id=1,
        title="Public Fest T-Shirt Pre-Order",
        slug="fest-tee-offer",
        item_name="Bio-Wash Fest Tee",
        version=1,
        state="READY",
        base_price_paise=59900,
        target_price_paise=39900,
        cost_price_paise=18000,      # SENSITIVE: ₹180 cost
        fixed_cost_paise=300000,     # SENSITIVE: ₹3,000 fixed cost
        voucher_deposit_paise=5000,  # ₹50 deposit
        voucher_discount_paise=20000,# ₹200 discount
        min_units=15,
        max_units=50,
        reserved_units=10,
        costs_verified=True,
    )
    db_session.add(campaign)
    db_session.commit()

    res = client.get("/public/campaigns/fest-tee-offer")
    assert res.status_code == 200
    data = res.json()

    # Approved public fields
    assert data["title"] == "Public Fest T-Shirt Pre-Order"
    assert data["item_name"] == "Bio-Wash Fest Tee"
    assert data["target_price_paise"] == 39900
    assert data["base_price_paise"] == 59900
    assert data["voucher_deposit_paise"] == 5000
    assert data["voucher_discount_paise"] == 20000
    assert data["total_spots"] == 50
    assert data["spots_left"] == 40
    assert data["is_active"] is True

    # STRICT HARD RULE #4: NEVER EXPOSE COSTS OR MARGINS
    assert "cost_price_paise" not in data
    assert "fixed_cost_paise" not in data
    assert "margin" not in data
    assert "budget" not in data
    assert "customers" not in data


# ---------------------------------------------------------------------------
# 5. Public POST /public/campaigns/{slug}/reservations (Atomic + Idempotent + Mock)
# ---------------------------------------------------------------------------

def test_atomic_and_idempotent_reservation(client, db_session, monkeypatch):
    # Legacy instant-confirm path (FEATURE_UPI_TOKEN off). Token flow: tests/test_upi_token.py
    monkeypatch.setattr(settings, "FEATURE_UPI_TOKEN", False)
    campaign = Campaign(
        merchant_id=1,
        title="Limited Edition Batch",
        slug="limited-batch",
        item_name="Jacket",
        version=1,
        state="READY",
        base_price_paise=129900,
        target_price_paise=89900,
        cost_price_paise=45000,
        voucher_deposit_paise=10000,  # ₹100 deposit
        min_units=5,
        max_units=10,
        reserved_units=0,
        costs_verified=True,
    )
    db_session.add(campaign)
    db_session.commit()

    res_payload = {
        "customer_name": "Aarav Sharma",
        "customer_phone": "9876543210",
        "customer_email": "aarav@gmail.com",
        "units": 2,
        "idempotency_key": "idemp-token-112233",
        "consent": True,
    }

    # First attempt: confirms reservation
    res1 = client.post("/public/campaigns/limited-batch/reservations", json=res_payload)
    assert res1.status_code == 201
    d1 = res1.json()
    assert d1["units_reserved"] == 2
    assert d1["deposit_paid_paise"] == 20000
    assert d1["status"] == "CONFIRMED"
    assert d1["voucher_code"].startswith("VOUCH-")
    assert d1["consent_at"] is not None

    # Verify spots in DB
    c_check = db_session.query(Campaign).filter_by(slug="limited-batch").first()
    assert c_check.reserved_units == 2

    # Verify Mock payment event created (Hard Rule #7)
    payment = db_session.query(PaymentEvent).filter_by(reservation_id=d1["reservation_id"]).first()
    assert payment is not None
    assert payment.payment_method == "UPI_MOCK"
    assert payment.status == "SUCCESS"

    # Second attempt with SAME idempotency key: must return same reservation without double-counting!
    res2 = client.post("/public/campaigns/limited-batch/reservations", json=res_payload)
    assert res2.status_code == 201
    d2 = res2.json()
    assert d2["reservation_id"] == d1["reservation_id"]
    assert d2["voucher_code"] == d1["voucher_code"]
    assert "Idempotent replay" in d2["message"]

    # Verify spots did NOT increment again
    db_session.refresh(c_check)
    assert c_check.reserved_units == 2


def test_overselling_rejection(client, db_session):
    campaign = Campaign(
        merchant_id=1,
        title="Last Spots Offer",
        slug="last-spots",
        item_name="T-Shirt",
        version=1,
        state="READY",
        base_price_paise=49900,
        target_price_paise=29900,
        cost_price_paise=15000,
        voucher_deposit_paise=5000,
        min_units=5,
        max_units=5,
        reserved_units=4,  # Only 1 spot left!
        costs_verified=True,
    )
    db_session.add(campaign)
    db_session.commit()

    # Request 2 spots when only 1 is left
    res_payload = {
        "customer_name": "Rohan",
        "customer_phone": "9876543212",
        "units": 2,
        "idempotency_key": "idemp-oversell-test",
        "consent": True,
    }

    res = client.post("/public/campaigns/last-spots/reservations", json=res_payload)
    assert res.status_code == 409
    assert "Overselling rejected" in res.json()["detail"]


@pytest.mark.asyncio
async def test_concurrent_double_submit_same_idempotency_key(db_session):
    """Simulate concurrent double-submit with same idempotency key using asyncio.gather."""
    campaign = Campaign(
        merchant_id=1,
        title="Concurrency Test",
        slug="concurrent-test",
        item_name="Tee",
        version=1,
        state="READY",
        base_price_paise=49900,
        target_price_paise=29900,
        cost_price_paise=15000,
        voucher_deposit_paise=5000,
        min_units=5,
        max_units=20,
        reserved_units=0,
        costs_verified=True,
    )
    db_session.add(campaign)
    db_session.commit()

    payload = {
        "customer_name": "Concurrent User",
        "customer_phone": "9876543219",
        "units": 3,
        "idempotency_key": "same-idemp-key-concurrent",
        "consent": True,
    }

    engine = db_session.get_bind()
    TestingSession = sessionmaker(bind=engine)

    def override_get_db():
        s = TestingSession()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_get_db

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
        r1, r2 = await asyncio.gather(
            ac.post("/public/campaigns/concurrent-test/reservations", json=payload),
            ac.post("/public/campaigns/concurrent-test/reservations", json=payload),
        )

    app.dependency_overrides.clear()

    assert r1.status_code == 201
    assert r2.status_code == 201

    d1, d2 = r1.json(), r2.json()
    # Both calls return the exact same reservation
    assert d1["reservation_id"] == d2["reservation_id"]
    assert d1["voucher_code"] == d2["voucher_code"]

    # DB only incremented once (3 units total, not 6)
    db_session.refresh(campaign)
    assert campaign.reserved_units == 3


# ---------------------------------------------------------------------------
# 6. Cancellation Recomputes Readiness & Regresses State
# ---------------------------------------------------------------------------

def test_cancel_reservation_recomputes_readiness_and_regresses_state(client, db_session):
    # Setup campaign at break-even = 18, buffered target = 22
    campaign = Campaign(
        merchant_id=1,
        title="Regression Test",
        slug="regress-test",
        item_name="T-Shirt",
        version=1,
        state="APPROVED",
        approved_version=1,
        base_price_paise=49900,
        target_price_paise=49900,
        cost_price_paise=22000,
        fixed_cost_paise=500000,
        voucher_deposit_paise=5000,
        min_units=18,
        max_units=50,
        reserved_units=25,
        costs_verified=True,
    )
    db_session.add(campaign)
    db_session.commit()

    # Two reservations: one with 20 units, one with 5 units (total 25 units >= 22 buffered target)
    res_large = Reservation(
        campaign_id=campaign.id,
        merchant_id=1,
        customer_name="Large Group",
        customer_phone="9999999991",
        units_reserved=20,
        deposit_paid_paise=100000,
        idempotency_key="idemp-large",
        voucher_code="VOUCH-LARGE",
        status="CONFIRMED",
    )
    res_small = Reservation(
        campaign_id=campaign.id,
        merchant_id=1,
        customer_name="Small Group",
        customer_phone="9999999992",
        units_reserved=5,
        deposit_paid_paise=25000,
        idempotency_key="idemp-small",
        voucher_code="VOUCH-SMALL",
        status="CONFIRMED",
    )
    db_session.add_all([res_large, res_small])
    db_session.commit()

    # Cancel the 20-unit reservation -> remaining confirmed units = 5 (< 22 buffered target)
    cancel_res = client.post(
        f"/api/campaigns/{campaign.id}/reservations/{res_large.id}/cancel",
        headers={"X-Merchant-Id": "1"},
    )
    assert cancel_res.status_code == 200
    cancel_data = cancel_res.json()

    assert cancel_data["reserved_units"] == 5
    # Demand dropped below target: state automatically regressed to VALIDATING!
    assert cancel_data["campaign_state"] == "VALIDATING"

    # Campaign in DB should reflect state regression and wiped approved_version
    db_session.refresh(campaign)
    assert campaign.state == "VALIDATING"
    assert campaign.approved_version is None


# ---------------------------------------------------------------------------
# 7. Merchant Ownership Checks on Every /api Route (Rule #5)
# ---------------------------------------------------------------------------

def test_merchant_ownership_enforcement(client, db_session):
    # Campaign belongs to Merchant 1
    campaign = Campaign(
        merchant_id=1,
        title="Merchant 1 Campaign",
        slug="m1-campaign",
        item_name="T-Shirt",
        version=1,
        state="DRAFT",
        base_price_paise=49900,
        target_price_paise=49900,
        cost_price_paise=22000,
        fixed_cost_paise=500000,
        voucher_deposit_paise=5000,
        costs_verified=True,
    )
    db_session.add(campaign)
    db_session.commit()

    # Merchant 2 attempts to view readiness: 403 Forbidden!
    r1 = client.get(f"/api/campaigns/{campaign.id}/readiness", headers={"X-Merchant-Id": "2"})
    assert r1.status_code == 403
    assert "Forbidden" in r1.json()["detail"]

    # Merchant 2 attempts to publish: 403 Forbidden!
    r2 = client.post(f"/api/campaigns/{campaign.id}/publish", headers={"X-Merchant-Id": "2"})
    assert r2.status_code == 403

    # Merchant 2 attempts to launch: 403 Forbidden!
    r3 = client.post(f"/api/campaigns/{campaign.id}/launch", headers={"X-Merchant-Id": "2"})
    assert r3.status_code == 403

    # Merchant 2 attempts to create campaign with mismatched merchant ID: 403 Forbidden!
    r4 = client.post(
        "/api/campaigns",
        json={
            "merchant_id": 1,
            "title": "Hack",
            "item_name": "Tee",
            "target_price_paise": 40000,
            "cost_price_paise": 20000,
        },
        headers={"X-Merchant-Id": "2"},
    )
    assert r4.status_code == 403
