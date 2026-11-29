"""Shared fixtures for new tests.

Existing test modules define their own `db_session` / `client` fixtures, which
take precedence over these, so this file does not change their behaviour.
"""

import os

# Tests must never hit the network: force the deterministic AI fallbacks.
os.environ["GEMINI_API_KEY"] = ""
os.environ["AI_ENABLED"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.config import settings  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import Campaign, DemandSignal, Merchant, hash_password  # noqa: E402

settings.GEMINI_API_KEY = None
settings.AI_ENABLED = False
# Never call ElevenLabs from tests (a local .env may enable it with a real key).
settings.ENABLE_ELEVENLABS = False
settings.ELEVENLABS_API_KEY = None
# Business-rule tests identify the merchant with X-Merchant-Id directly. The session-token layer in
# front of it (app/middleware.py) is switched on and attacked in tests/test_security.py.
settings.AUTH_REQUIRE_TOKEN = False


@pytest.fixture(autouse=True)
def _fresh_rate_limits():
    from app.middleware import login_limiter, public_write_limiter
    login_limiter.reset()
    public_write_limiter.reset()
    yield

M1 = {"X-Merchant-Id": "1"}
M2 = {"X-Merchant-Id": "2"}


def make_campaign(session, **overrides) -> Campaign:
    """Reference economics: ₹499 price, ₹220 variable, ₹5,000 fixed."""
    fields = dict(
        merchant_id=1,
        title="College Fest T-Shirts",
        slug="fest-tees",
        item_name="Black Cotton Tee",
        version=1,
        state="VALIDATING",
        base_price_paise=69_900,
        target_price_paise=49_900,
        cost_price_paise=22_000,
        fixed_cost_paise=500_000,
        voucher_deposit_paise=5_000,
        min_units=18,
        max_units=50,
        reserved_units=0,
        production_days=1,
        costs_verified=True,
    )
    fields.update(overrides)
    c = Campaign(**fields)
    session.add(c)
    session.commit()
    session.refresh(c)
    return c


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    for mid, name, email in [
        (1, "Sharma Print Studio", "sharma@printstudio.com"),
        (2, "Gupta Garments", "gupta@garments.com"),
    ]:
        session.add(
            Merchant(
                id=mid,
                name=name,
                email=email,
                hashed_password=hash_password("pw"),
                capabilities=["printer", "design_skill", "screen_printing"],
                capacity_per_day=50,
                budget_paise=2_000_000,
            )
        )
    session.add_all(
        [
            DemandSignal(id=1, merchant_id=1, source="whatsapp", raw_text="80 tshirts chahiye", category="t_shirt"),
            DemandSignal(id=2, merchant_id=2, source="whatsapp", raw_text="Gupta private enquiry", category="t_shirt"),
        ]
    )
    session.commit()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture
def client(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
