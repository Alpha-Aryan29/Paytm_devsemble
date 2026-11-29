"""Reservations are atomic (no overselling under concurrency) and only on live campaigns."""

import os
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models.entities import Campaign, Merchant, Reservation, hash_password
from tests.conftest import make_campaign


def _payload(units=1, key=None):
    return {
        "customer_name": "Student",
        "customer_phone": "9876500000",
        "units": units,
        "idempotency_key": key or str(uuid.uuid4()),
        "consent": True,
    }


@pytest.mark.parametrize("state", ["DRAFT", "PAUSED", "CANCELLED", "IN_PRODUCTION", "FULFILLED"])
def test_reservation_rejected_when_campaign_not_live(client, db_session, state):
    c = make_campaign(db_session, state=state, slug=f"s-{state.lower()}")
    resp = client.post(f"/public/campaigns/{c.slug}/reservations", json=_payload())
    assert resp.status_code == 409
    db_session.refresh(c)
    assert c.reserved_units == 0
    assert db_session.query(Reservation).count() == 0


@pytest.mark.parametrize("state", ["VALIDATING", "READY", "APPROVED"])
def test_reservation_accepted_when_live(client, db_session, state):
    c = make_campaign(db_session, state=state, slug=f"live-{state.lower()}", approved_version=1)
    resp = client.post(f"/public/campaigns/{c.slug}/reservations", json=_payload(units=2))
    assert resp.status_code == 201
    db_session.refresh(c)
    assert c.reserved_units == 2


def test_oversell_rejected_and_counter_unchanged(client, db_session):
    c = make_campaign(db_session, max_units=5, reserved_units=4)
    resp = client.post(f"/public/campaigns/{c.slug}/reservations", json=_payload(units=2))
    assert resp.status_code == 409
    db_session.refresh(c)
    assert c.reserved_units == 4


def test_concurrent_reservations_never_oversell():
    """20 parallel requests for a 5-spot campaign: exactly 5 succeed, counter matches rows."""
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False, "timeout": 30})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)

    setup = Session()
    setup.add(Merchant(id=1, name="M", email="m@x.com", hashed_password=hash_password("p"),
                       capabilities=[], capacity_per_day=50, budget_paise=2_000_000))
    setup.commit()
    make_campaign(setup, slug="race", max_units=5)
    setup.close()

    def per_request_db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = per_request_db
    try:
        client = TestClient(app)
        with ThreadPoolExecutor(max_workers=10) as pool:
            codes = list(pool.map(
                lambda _: client.post("/public/campaigns/race/reservations", json=_payload()).status_code,
                range(20),
            ))
    finally:
        app.dependency_overrides.clear()

    check = Session()
    try:
        campaign = check.query(Campaign).filter_by(slug="race").one()
        rows = check.query(Reservation).count()
        assert codes.count(201) == 5
        assert all(c in (201, 409) for c in codes)
        assert campaign.reserved_units == 5
        assert rows == 5
    finally:
        check.close()
        engine.dispose()
        os.unlink(path)
