"""Tests for the MOCK payment adapter: POST /api/payments/mock-event.

Hard Rule #7: Payments are a labeled MOCK adapter only. ENV=production refuses the endpoint.
Hard Rule #1: All money is integer paise.
Hard Rule #5: Merchant ownership enforced.
Reservations and payments are tracked separately.
"""

import os
import tempfile
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models.entities import (
    Campaign,
    Merchant,
    PaymentEvent,
    Reservation,
    hash_password,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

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

    # Seed Merchant
    merchant = Merchant(
        id=1,
        name="Sharma Print Studio",
        email="sharma@printstudio.com",
        hashed_password=hash_password("pass123"),
        capabilities=["printer", "design_skill"],
        capacity_per_day=50,
        budget_paise=2000000,
    )
    session.add(merchant)
    session.commit()

    # Seed a campaign so we can link reservations
    campaign = Campaign(
        id=1,
        merchant_id=1,
        title="College Fest Tees",
        slug="college-fest-tees-abc123",
        item_name="Custom T-Shirt",
        base_price_paise=67000,
        target_price_paise=49900,
        cost_price_paise=22000,
        fixed_cost_paise=500000,
        voucher_deposit_paise=5000,
        voucher_discount_paise=0,
        min_units=18,
        max_units=50,
        reserved_units=1,
        production_days=1,
        costs_verified=True,
        state="APPROVED",
        version=1,
        approved_version=1,
    )
    session.add(campaign)
    session.commit()

    # Seed a reservation to link payment events to
    reservation = Reservation(
        id=1,
        campaign_id=1,
        merchant_id=1,
        customer_name="Ravi",
        customer_phone="9876543210",
        units_reserved=1,
        deposit_paid_paise=5000,
        idempotency_key="res-idem-001",
        voucher_code="VOUCHER-001",
        status="CONFIRMED",
    )
    session.add(reservation)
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
    def _override():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestMockPaymentEndpoint:
    """POST /api/payments/mock-event"""

    def test_create_payment_event_success(self, client):
        event_id = str(uuid.uuid4())
        resp = client.post(
            "/api/payments/mock-event",
            json={
                "event_id": event_id,
                "merchant_id": 1,
                "amount_paise": 5000,
                "status": "SUCCESS",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["event_id"] == event_id
        assert data["amount_paise"] == 5000
        assert data["payment_method"] == "UPI_MOCK"
        assert data["currency"] == "INR"
        assert data["is_duplicate"] is False
        assert "MOCK" in data["message"]

    def test_create_payment_with_reservation_link(self, client):
        event_id = str(uuid.uuid4())
        resp = client.post(
            "/api/payments/mock-event",
            json={
                "event_id": event_id,
                "reservation_id": 1,
                "merchant_id": 1,
                "amount_paise": 5000,
                "status": "SUCCESS",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["reservation_id"] == 1
        assert data["is_duplicate"] is False

    def test_duplicate_event_id_is_ignored(self, client):
        """Same event_id submitted twice → second returns is_duplicate=True."""
        event_id = str(uuid.uuid4())
        payload = {
            "event_id": event_id,
            "merchant_id": 1,
            "amount_paise": 5000,
            "status": "SUCCESS",
        }

        resp1 = client.post("/api/payments/mock-event", json=payload)
        assert resp1.status_code == 200
        assert resp1.json()["is_duplicate"] is False

        resp2 = client.post("/api/payments/mock-event", json=payload)
        assert resp2.status_code == 200
        data2 = resp2.json()
        assert data2["is_duplicate"] is True
        assert data2["event_id"] == event_id
        # Same ID returned
        assert data2["id"] == resp1.json()["id"]

    def test_nonexistent_merchant_404(self, client):
        resp = client.post(
            "/api/payments/mock-event",
            json={
                "event_id": str(uuid.uuid4()),
                "merchant_id": 999,
                "amount_paise": 5000,
                "status": "SUCCESS",
            },
        )
        assert resp.status_code == 404

    def test_nonexistent_reservation_404(self, client):
        resp = client.post(
            "/api/payments/mock-event",
            json={
                "event_id": str(uuid.uuid4()),
                "reservation_id": 999,
                "merchant_id": 1,
                "amount_paise": 5000,
                "status": "SUCCESS",
            },
        )
        assert resp.status_code == 404

    def test_merchant_id_mismatch_forbidden(self, client):
        """X-Merchant-Id header disagrees with body merchant_id."""
        resp = client.post(
            "/api/payments/mock-event",
            json={
                "event_id": str(uuid.uuid4()),
                "merchant_id": 1,
                "amount_paise": 5000,
                "status": "SUCCESS",
            },
            headers={"X-Merchant-Id": "2"},
        )
        assert resp.status_code == 403

    def test_payment_without_reservation(self, client):
        """Payments are tracked separately — reservation_id is optional."""
        event_id = str(uuid.uuid4())
        resp = client.post(
            "/api/payments/mock-event",
            json={
                "event_id": event_id,
                "merchant_id": 1,
                "amount_paise": 10000,
                "status": "SUCCESS",
            },
        )
        assert resp.status_code == 200
        assert resp.json()["reservation_id"] is None

    def test_invalid_status_rejected(self, client):
        resp = client.post(
            "/api/payments/mock-event",
            json={
                "event_id": str(uuid.uuid4()),
                "merchant_id": 1,
                "amount_paise": 5000,
                "status": "BOGUS",
            },
        )
        assert resp.status_code == 422  # Pydantic validation error

    def test_zero_amount_rejected(self, client):
        resp = client.post(
            "/api/payments/mock-event",
            json={
                "event_id": str(uuid.uuid4()),
                "merchant_id": 1,
                "amount_paise": 0,
                "status": "SUCCESS",
            },
        )
        assert resp.status_code == 422  # gt=0 validation


class TestMockPaymentProductionGuard:
    """ENV=production must refuse the endpoint entirely."""

    def test_refused_in_production(self, db_session, monkeypatch):
        from app.config import settings

        original_env = settings.ENV
        monkeypatch.setattr(settings, "ENV", "production")

        def _override():
            try:
                yield db_session
            finally:
                pass

        app.dependency_overrides[get_db] = _override
        try:
            with TestClient(app) as c:
                resp = c.post(
                    "/api/payments/mock-event",
                    json={
                        "event_id": str(uuid.uuid4()),
                        "merchant_id": 1,
                        "amount_paise": 5000,
                        "status": "SUCCESS",
                    },
                )
                assert resp.status_code == 403
                assert "production" in resp.json()["detail"].lower()
        finally:
            monkeypatch.setattr(settings, "ENV", original_env)
            app.dependency_overrides.clear()

    def test_allowed_in_mock_env(self, client):
        """Sanity: works fine when ENV=MOCK (default test env)."""
        resp = client.post(
            "/api/payments/mock-event",
            json={
                "event_id": str(uuid.uuid4()),
                "merchant_id": 1,
                "amount_paise": 5000,
                "status": "SUCCESS",
            },
        )
        assert resp.status_code == 200
