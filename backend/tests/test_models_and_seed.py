import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import IntegrityError

from app.database import Base
from app.models.entities import (
    Merchant,
    DemandSignal,
    Opportunity,
    Campaign,
    LaunchPlan,
    Reservation,
    PaymentEvent,
    hash_password,
    verify_password,
)


@pytest.fixture
def db_session():
    # In-memory SQLite for test isolation
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        yield session
    finally:
        session.close()


def test_merchant_creation_and_auth(db_session):
    merchant = Merchant(
        name="Sharma Print Studio",
        email="sharma@printstudio.com",
        hashed_password=hash_password("sharma123"),
        capabilities=["printer", "design_skill", "screen_printing"],
        capacity_per_day=50,
        budget_paise=2000000,  # ₹20,000 in integer paise
    )
    db_session.add(merchant)
    db_session.commit()

    saved = db_session.query(Merchant).filter_by(email="sharma@printstudio.com").first()
    assert saved is not None
    assert saved.name == "Sharma Print Studio"
    assert saved.capacity_per_day == 50
    assert saved.budget_paise == 2000000
    assert "printer" in saved.capabilities
    assert "design_skill" in saved.capabilities
    assert verify_password("sharma123", saved.hashed_password)
    assert not verify_password("wrongpass", saved.hashed_password)


def test_campaign_prices_in_paise_and_state(db_session):
    merchant = Merchant(
        name="Sharma Print Studio",
        email="test@merchant.com",
        hashed_password=hash_password("pass"),
        capabilities=["printer"],
        capacity_per_day=50,
        budget_paise=2000000,
    )
    db_session.add(merchant)
    db_session.commit()

    campaign = Campaign(
        merchant_id=merchant.id,
        title="College Fest T-Shirt Flash Offer",
        slug="college-fest-tshirt-flash",
        item_name="Bio-Wash Fest T-Shirt",
        version=1,
        state="DRAFT",
        base_price_paise=49900,     # ₹499.00
        target_price_paise=29900,   # ₹299.00
        cost_price_paise=18000,     # ₹180.00
        voucher_deposit_paise=5000, # ₹50.00
        min_units=20,
        max_units=50,
    )
    db_session.add(campaign)
    db_session.commit()

    saved_c = db_session.query(Campaign).filter_by(slug="college-fest-tshirt-flash").first()
    assert saved_c.version == 1
    assert saved_c.state == "DRAFT"
    assert isinstance(saved_c.base_price_paise, int)
    assert saved_c.target_price_paise == 29900


def test_reservation_idempotency_unique_constraint(db_session):
    merchant = Merchant(
        name="M", email="m@m.com", hashed_password="h", capabilities=[], capacity_per_day=10, budget_paise=100000
    )
    db_session.add(merchant)
    db_session.commit()

    campaign = Campaign(
        merchant_id=merchant.id,
        title="Offer",
        slug="offer-1",
        item_name="Item",
        base_price_paise=10000,
        target_price_paise=8000,
        cost_price_paise=5000,
    )
    db_session.add(campaign)
    db_session.commit()

    res1 = Reservation(
        campaign_id=campaign.id,
        merchant_id=merchant.id,
        customer_name="Aarav Sharma",
        customer_phone="9876543210",
        deposit_paid_paise=5000,
        idempotency_key="unique-key-12345",
        voucher_code="VOUCH-001",
    )
    db_session.add(res1)
    db_session.commit()

    # Second reservation with duplicate idempotency_key must fail
    res2 = Reservation(
        campaign_id=campaign.id,
        merchant_id=merchant.id,
        customer_name="Duplicate User",
        customer_phone="9876543211",
        deposit_paid_paise=5000,
        idempotency_key="unique-key-12345",
        voucher_code="VOUCH-002",
    )
    db_session.add(res2)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_payment_event_uniqueness(db_session):
    merchant = Merchant(
        name="M2", email="m2@m.com", hashed_password="h", capabilities=[], capacity_per_day=10, budget_paise=100000
    )
    db_session.add(merchant)
    db_session.commit()

    pe1 = PaymentEvent(
        event_id="EVT-001",
        merchant_id=merchant.id,
        amount_paise=5000,
        status="SUCCESS",
        payment_method="UPI",
    )
    db_session.add(pe1)
    db_session.commit()

    pe2 = PaymentEvent(
        event_id="EVT-001",
        merchant_id=merchant.id,
        amount_paise=5000,
        status="SUCCESS",
        payment_method="UPI",
    )
    db_session.add(pe2)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_synthetic_enquiries_csv_structure():
    import csv
    from pathlib import Path

    candidates = [
        Path("data/enquiries.csv"),
        Path("../data/enquiries.csv"),
        Path(__file__).resolve().parent.parent.parent / "data" / "enquiries.csv",
    ]
    csv_path = next((p for p in candidates if p.exists()), None)
    assert csv_path is not None, "data/enquiries.csv must exist"

    with open(csv_path, mode="r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    assert len(rows) == 40
    t_shirts = [r for r in rows if r["category"] == "t_shirt"]
    hoodies_mugs = [r for r in rows if r["category"] in ("hoodie", "mug")]
    noise = [r for r in rows if r["category"] == "noise"]

    assert len(t_shirts) == 18, f"Expected 18 t_shirts, got {len(t_shirts)}"
    assert len(hoodies_mugs) == 6, f"Expected 6 hoodies/mugs, got {len(hoodies_mugs)}"
    assert len(noise) == 16, f"Expected 16 noise items, got {len(noise)}"
    assert all(r["is_synthetic"] == "TRUE" for r in rows)
