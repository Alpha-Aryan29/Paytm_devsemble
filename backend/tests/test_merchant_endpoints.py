import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models.entities import (
    Campaign,
    DemandSignal,
    Merchant,
    hash_password,
)


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine)
    session = TestingSession()

    merchant = Merchant(
        id=1,
        name="Sharma Print Studio",
        email="sharma@printstudio.com",
        hashed_password=hash_password("sharma123"),
        capabilities=["printer", "design_skill", "screen_printing"],
        capacity_per_day=50,
        budget_paise=2000000,
    )
    session.add(merchant)

    # Seed signal for evidence drawer
    sig = DemandSignal(
        id=1,
        merchant_id=1,
        source="whatsapp",
        raw_text="80 black cotton T-shirts chahiye",
        category="t_shirt",
        detected_quantity=80,
        intent_score=95,
        status="RAW",
    )
    session.add(sig)

    campaign = Campaign(
        id=1,
        merchant_id=1,
        title="College Fest T-Shirts",
        slug="college-fest-tshirts",
        item_name="Bio-Wash Tee",
        version=1,
        state="APPROVED",
        approved_version=1,
        base_price_paise=59900,
        target_price_paise=39900,
        cost_price_paise=18000,
        fixed_cost_paise=500000,
        voucher_deposit_paise=5000,
        min_units=18,
        max_units=50,
        reserved_units=25,
        costs_verified=True,
    )
    session.add(campaign)
    session.commit()

    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    test_client = TestClient(app)
    try:
        yield test_client
    finally:
        app.dependency_overrides.clear()


def test_merchant_login_success_and_failure(client):
    # Success
    res = client.post("/api/auth/login", json={"email": "sharma@printstudio.com", "password": "sharma123"})
    assert res.status_code == 200
    data = res.json()
    assert data["merchant"]["email"] == "sharma@printstudio.com"
    assert data["merchant"]["capacity_per_day"] == 50
    assert data["merchant"]["budget_paise"] == 2000000

    # Failure
    res_fail = client.post("/api/auth/login", json={"email": "sharma@printstudio.com", "password": "wrongpassword"})
    assert res_fail.status_code == 401


def test_economics_simulate_endpoint(client):
    payload = {
        "price_paise": 49900,
        "variable_cost_paise": 22000,
        "fixed_cost_paise": 500000,
        "buffer_pct": 0.20,
        "units_list": [10, 18, 45, 60],
    }
    res = client.post("/api/economics/simulate", json=payload)
    assert res.status_code == 200
    data = res.json()

    assert data["contribution_paise"] == 27900
    assert data["break_even_units"] == 18
    assert data["buffered_target_units"] == 22
    assert len(data["stress_table"]) == 4

    # 60 units net contribution 1,174,000 paise
    row_60 = next(r for r in data["stress_table"] if r["units"] == 60)
    assert row_60["net_contribution_paise"] == 1174000
    assert row_60["is_profitable"] is True


def test_update_campaign_parameters_bumps_version_and_invalidates_approval(client, db_session):
    # Initial state is APPROVED with version 1
    c = db_session.query(Campaign).filter_by(id=1).first()
    assert c.version == 1
    assert c.approved_version == 1
    assert c.state == "APPROVED"

    # Edit target price
    res = client.patch(
        "/api/campaigns/1",
        json={"target_price_paise": 44900},
        headers={"X-Merchant-Id": "1"},
    )
    assert res.status_code == 200
    data = res.json()

    # Version bumped to 2
    assert data["version"] == 2
    assert data["target_price_paise"] == 44900

    # Approval wiped and state regressed to VALIDATING
    db_session.refresh(c)
    assert c.version == 2
    assert c.approved_version is None
    assert c.state == "VALIDATING"


def test_evidence_drawer_signals_endpoint(client):
    res = client.get("/api/opportunities/signals?ids=1", headers={"X-Merchant-Id": "1"})
    assert res.status_code == 200
    signals = res.json()
    assert len(signals) == 1
    assert signals[0]["id"] == 1
    assert signals[0]["detected_quantity"] == 80
    assert "80 black cotton" in signals[0]["raw_text"]
