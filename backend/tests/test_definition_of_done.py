"""Definition of Done Acceptance Tests (Section 15 of PROPOSAL.md).

These are end-to-end scenario tests that prove the six hard invariants:

  1. Negative margin rejection
  2. Low-demand blocked (campaign cannot launch with insufficient demand)
  3. Capacity overbooking (reservation overselling rejected)
  4. Evidence fidelity (fake IDs rejected; bad JSON rejected by Pydantic)
  5. Merchant A vs B isolation (tenant boundary enforcement)
  6. Payment idempotency (duplicate event_ids are ignored, not double-counted)
"""

import os
import json
import tempfile
import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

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
from app.engine.economics import contribution_per_unit
from app.engine.readiness import (
    CampaignState,
    evaluate_readiness,
    transition_campaign,
    InvalidStateTransitionError,
)
from app.engine.ranking import validate_evidence_ids, InvalidEvidenceError
from app.schemas.extraction import EnquiryExtraction


# ---------------------------------------------------------------------------
# Shared Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def db_session():
    """Create a fresh SQLite DB per test with two merchants for isolation tests."""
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

    # --- Merchant A: Sharma Print Studio ---
    merchant_a = Merchant(
        id=1,
        name="Sharma Print Studio",
        email="sharma@printstudio.com",
        hashed_password=hash_password("sharma123"),
        capabilities=["printer", "design_skill", "screen_printing"],
        capacity_per_day=50,
        budget_paise=2_000_000,  # ₹20,000
    )

    # --- Merchant B: Gupta Prints ---
    merchant_b = Merchant(
        id=2,
        name="Gupta Prints",
        email="gupta@prints.com",
        hashed_password=hash_password("gupta456"),
        capabilities=["printer"],
        capacity_per_day=30,
        budget_paise=1_000_000,  # ₹10,000
    )

    session.add_all([merchant_a, merchant_b])
    session.commit()

    # Seed demand signals (evidence) for Merchant A
    for i in range(1, 6):
        session.add(DemandSignal(
            id=i,
            merchant_id=1,
            source="synthetic",
            raw_text=f"Need {i * 10} custom tees for college fest",
            category="t_shirt",
            detected_quantity=i * 10,
            intent_score=90,
            status="PROCESSED",
        ))
    session.commit()

    # Seed Opportunity for Merchant A
    opp_a = Opportunity(
        id=1,
        merchant_id=1,
        title="College Fest Custom T-Shirts",
        product_category="t_shirt",
        demand_summary="Multiple enquiries for college fest tees",
        estimated_units=200,
        evidence_signal_ids=[1, 2, 3, 4, 5],
        confidence_score=92,
    )
    session.add(opp_a)
    session.commit()

    # Seed Opportunity for Merchant B (with different signals)
    for i in range(6, 9):
        session.add(DemandSignal(
            id=i,
            merchant_id=2,
            source="synthetic",
            raw_text=f"Hoodie order enquiry #{i}",
            category="hoodie",
            detected_quantity=20,
            intent_score=80,
            status="PROCESSED",
        ))
    session.commit()

    opp_b = Opportunity(
        id=2,
        merchant_id=2,
        title="Winter Hoodies",
        product_category="hoodie",
        demand_summary="Hoodie demand from campus",
        estimated_units=60,
        evidence_signal_ids=[6, 7, 8],
        confidence_score=78,
    )
    session.add(opp_b)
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


def _create_campaign(
    db_session,
    *,
    merchant_id=1,
    campaign_id=None,
    slug=None,
    target_price_paise=49_900,
    cost_price_paise=22_000,
    fixed_cost_paise=500_000,
    max_units=50,
    reserved_units=0,
    production_days=1,
    costs_verified=True,
    state="DRAFT",
    version=1,
    approved_version=None,
):
    """Helper to seed a campaign in the test DB."""
    slug = slug or f"test-campaign-{uuid.uuid4().hex[:6]}"
    campaign = Campaign(
        merchant_id=merchant_id,
        opportunity_id=1 if merchant_id == 1 else 2,
        title="Test Campaign",
        slug=slug,
        item_name="Custom T-Shirt",
        base_price_paise=int(target_price_paise * 1.35),
        target_price_paise=target_price_paise,
        cost_price_paise=cost_price_paise,
        fixed_cost_paise=fixed_cost_paise,
        voucher_deposit_paise=5_000,
        voucher_discount_paise=0,
        min_units=18,
        max_units=max_units,
        reserved_units=reserved_units,
        production_days=production_days,
        costs_verified=costs_verified,
        state=state,
        version=version,
        approved_version=approved_version,
    )
    if campaign_id:
        campaign.id = campaign_id
    db_session.add(campaign)
    db_session.commit()
    db_session.refresh(campaign)
    return campaign


def _create_reservations(db_session, campaign, count, units_each=1, status="CONFIRMED"):
    """Seed N reservations for a campaign."""
    reservations = []
    for i in range(count):
        r = Reservation(
            campaign_id=campaign.id,
            merchant_id=campaign.merchant_id,
            customer_name=f"Customer {i + 1}",
            customer_phone=f"98765{i:05d}",
            units_reserved=units_each,
            deposit_paid_paise=campaign.voucher_deposit_paise * units_each,
            idempotency_key=f"idem-{campaign.id}-{i}-{uuid.uuid4().hex[:6]}",
            voucher_code=f"V-{campaign.id}-{i}-{uuid.uuid4().hex[:6]}",
            status=status,
            consent_at=datetime.now(timezone.utc),
        )
        db_session.add(r)
        reservations.append(r)
    db_session.commit()
    for r in reservations:
        db_session.refresh(r)
    return reservations


# ===========================================================================
# DoD 1: NEGATIVE MARGIN REJECTION
# ===========================================================================

class TestNegativeMarginRejection:
    """A campaign where price <= variable cost must be blocked from launch."""

    def test_engine_rejects_price_lte_variable_cost(self):
        """contribution_per_unit raises ValueError when price <= cost."""
        with pytest.raises(ValueError, match="must be strictly greater"):
            contribution_per_unit(price_paise=22_000, variable_cost_paise=22_000)

        with pytest.raises(ValueError, match="must be strictly greater"):
            contribution_per_unit(price_paise=20_000, variable_cost_paise=22_000)

    def test_readiness_gate_fails_on_negative_margin(self, db_session):
        """Positive margin gate must fail when price < cost."""
        campaign = _create_campaign(
            db_session,
            target_price_paise=20_000,
            cost_price_paise=22_000,
            fixed_cost_paise=0,
        )
        merchant = db_session.query(Merchant).filter(Merchant.id == 1).first()
        reservations = _create_reservations(db_session, campaign, count=25)

        report = evaluate_readiness(campaign, reservations, merchant)

        assert report.gates["positive_margin"].passed is False
        assert report.is_ready is False

    def test_launch_blocked_on_negative_margin_via_api(self, client, db_session):
        """POST /api/campaigns/{id}/launch must refuse when margin is negative."""
        campaign = _create_campaign(
            db_session,
            target_price_paise=20_000,
            cost_price_paise=25_000,
            state="DRAFT",
        )
        resp = client.post(
            f"/api/campaigns/{campaign.id}/launch",
            headers={"X-Merchant-Id": "1"},
        )
        assert resp.status_code == 400
        assert "positive_margin" in resp.json()["detail"].lower() or "failing gates" in resp.json()["detail"].lower()


# ===========================================================================
# DoD 2: LOW-DEMAND BLOCKED
# ===========================================================================

class TestLowDemandBlocked:
    """Campaign cannot progress to READY if demand < buffered target."""

    def test_demand_gate_fails_with_zero_reservations(self, db_session):
        """With 0 reservations, demand gate must fail."""
        campaign = _create_campaign(db_session, fixed_cost_paise=500_000)
        merchant = db_session.query(Merchant).filter(Merchant.id == 1).first()

        report = evaluate_readiness(campaign, [], merchant)

        assert report.gates["demand"].passed is False
        assert report.confirmed_units == 0
        assert report.buffered_target_units > 0

    def test_demand_gate_fails_below_buffered_target(self, db_session):
        """With reservations below buffered target, demand gate must fail.

        price=49900, cost=22000 → contribution=27900
        fixed=500000 → break_even=ceil(500000/27900)=18
        buffered(18, 20%) = ceil(18*1.2) = 22
        So 10 reservations < 22 → gate fails.
        """
        campaign = _create_campaign(db_session)
        merchant = db_session.query(Merchant).filter(Merchant.id == 1).first()
        reservations = _create_reservations(db_session, campaign, count=10)

        report = evaluate_readiness(campaign, reservations, merchant)

        assert report.break_even_units == 18
        assert report.buffered_target_units == 22
        assert report.confirmed_units == 10
        assert report.gates["demand"].passed is False
        assert report.is_ready is False

    def test_transition_to_ready_blocked_when_demand_low(self, db_session):
        """State machine must refuse VALIDATING → READY when demand gate fails."""
        campaign = _create_campaign(db_session, state="VALIDATING")
        merchant = db_session.query(Merchant).filter(Merchant.id == 1).first()
        reservations = _create_reservations(db_session, campaign, count=5)

        with pytest.raises(InvalidStateTransitionError, match="demand"):
            transition_campaign(campaign, CampaignState.READY, reservations, merchant)

    def test_launch_api_blocked_on_low_demand(self, client, db_session):
        """POST /api/campaigns/{id}/launch must refuse when demand is insufficient."""
        campaign = _create_campaign(db_session)
        _create_reservations(db_session, campaign, count=3)

        resp = client.post(
            f"/api/campaigns/{campaign.id}/launch",
            headers={"X-Merchant-Id": "1"},
        )
        assert resp.status_code == 400
        detail = resp.json()["detail"].lower()
        assert "demand" in detail or "failing gates" in detail


# ===========================================================================
# DoD 3: CAPACITY OVERBOOKING
# ===========================================================================

class TestCapacityOverbooking:
    """Reservations must not exceed campaign max_units."""

    def test_overselling_rejected_via_api(self, client, db_session):
        """Reserving more units than spots left must return 409 Conflict."""
        campaign = _create_campaign(
            db_session,
            max_units=5,
            reserved_units=4,
            state="APPROVED",
            approved_version=1,
        )
        slug = campaign.slug

        # Try to reserve 3 units when only 1 spot left
        resp = client.post(
            f"/public/campaigns/{slug}/reservations",
            json={
                "customer_name": "Test",
                "customer_phone": "9876543210",
                "units": 3,
                "idempotency_key": str(uuid.uuid4()),
                "consent": True,
            },
        )
        assert resp.status_code == 409
        assert "overselling" in resp.json()["detail"].lower() or "spot" in resp.json()["detail"].lower()

    def test_exact_capacity_reservation_succeeds(self, client, db_session):
        """Reserving exactly the last spot must succeed."""
        campaign = _create_campaign(
            db_session,
            max_units=5,
            reserved_units=4,
            state="APPROVED",
            approved_version=1,
        )
        slug = campaign.slug

        resp = client.post(
            f"/public/campaigns/{slug}/reservations",
            json={
                "customer_name": "LastSpot",
                "customer_phone": "9876543999",
                "units": 1,
                "idempotency_key": str(uuid.uuid4()),
                "consent": True,
            },
        )
        assert resp.status_code == 201

    def test_capacity_gate_fails_when_demand_exceeds_production_capacity(self, db_session):
        """60 reserved but capacity 50 → capacity gate blocked."""
        campaign = _create_campaign(
            db_session,
            max_units=100,
            production_days=1,  # 50 capacity/day × 1 day = 50 max
        )
        merchant = db_session.query(Merchant).filter(Merchant.id == 1).first()
        assert merchant.capacity_per_day == 50

        reservations = _create_reservations(db_session, campaign, count=60)

        report = evaluate_readiness(campaign, reservations, merchant)

        assert report.gates["capacity"].passed is False
        assert report.confirmed_units == 60
        assert report.capacity_units == 50
        assert "exceeds" in report.gates["capacity"].reason.lower()


# ===========================================================================
# DoD 4: EVIDENCE FIDELITY
# ===========================================================================

class TestEvidenceFidelity:
    """Fake evidence IDs are rejected; bad JSON fails Pydantic validation."""

    def test_fake_evidence_ids_rejected_by_engine(self, db_session):
        """Referencing nonexistent DemandSignal IDs must raise InvalidEvidenceError."""
        with pytest.raises(InvalidEvidenceError, match="nonexistent evidence IDs"):
            validate_evidence_ids([1, 2, 9999, 8888], db_session)

    def test_empty_evidence_ids_rejected(self, db_session):
        """Empty evidence list must be rejected."""
        with pytest.raises(InvalidEvidenceError, match="at least one"):
            validate_evidence_ids([], db_session)

    def test_valid_evidence_ids_pass(self, db_session):
        """Known seeded IDs 1-5 must pass validation."""
        validate_evidence_ids([1, 2, 3, 4, 5], db_session)  # Should not raise

    def test_bad_json_rejected_by_pydantic_extraction_schema(self):
        """Malformed extraction output must fail Pydantic validation."""
        from pydantic import ValidationError

        # Missing required fields
        with pytest.raises(ValidationError):
            EnquiryExtraction(**{"intent": "test"})

        # confidence out of range
        with pytest.raises(ValidationError):
            EnquiryExtraction(
                intent="test",
                item="t_shirt",
                quantity=10,
                is_buying_intent=True,
                confidence=5.0,  # Must be 0-1
            )

        # Wrong type for is_buying_intent
        with pytest.raises(ValidationError):
            EnquiryExtraction(
                intent="test",
                item="t_shirt",
                quantity=10,
                is_buying_intent="maybe",  # Must be bool
                confidence=0.9,
            )

    def test_valid_extraction_schema_passes(self):
        """Well-formed extraction must pass Pydantic."""
        e = EnquiryExtraction(
            intent="bulk_tshirt_order",
            item="t_shirt",
            quantity=80,
            is_buying_intent=True,
            confidence=0.92,
        )
        assert e.quantity == 80
        assert e.is_buying_intent is True

    def test_opportunity_generation_rejects_fabricated_ids_via_api(self, client, db_session):
        """The /api/opportunities/generate endpoint must reject opportunities with fake evidence IDs.

        We test this indirectly by verifying the ranking engine validation layer.
        The API calls rank_and_validate_opportunities which calls validate_evidence_ids.
        """
        # Direct engine test: fabricated IDs raise
        from app.engine.ranking import rank_and_validate_opportunities

        class FakeOpp:
            title = "Fake"
            description = "Fake opp"
            demand_summary = "Fake demand"
            product_category = "t_shirt"
            estimated_units = 100
            evidence_signal_ids = [1, 2, 99999]
            confidence_score = 90
            signal_count = 3

        merchant = db_session.query(Merchant).filter(Merchant.id == 1).first()

        with pytest.raises(InvalidEvidenceError, match="99999"):
            rank_and_validate_opportunities([FakeOpp()], merchant, db_session)


# ===========================================================================
# DoD 5: MERCHANT A vs B ISOLATION
# ===========================================================================

class TestMerchantIsolation:
    """Merchant A must never access Merchant B's data and vice versa."""

    def test_merchant_a_cannot_view_merchant_b_campaign(self, client, db_session):
        """GET /api/campaigns/{id} with wrong merchant header → 403."""
        campaign_b = _create_campaign(
            db_session,
            merchant_id=2,
            slug="gupta-hoodie",
        )

        resp = client.get(
            f"/api/campaigns/{campaign_b.id}",
            headers={"X-Merchant-Id": "1"},
        )
        assert resp.status_code == 403

    def test_merchant_a_cannot_launch_merchant_b_campaign(self, client, db_session):
        """POST /api/campaigns/{id}/launch with wrong merchant → 403."""
        campaign_b = _create_campaign(
            db_session,
            merchant_id=2,
            slug="gupta-tees",
        )

        resp = client.post(
            f"/api/campaigns/{campaign_b.id}/launch",
            headers={"X-Merchant-Id": "1"},
        )
        assert resp.status_code == 403

    def test_merchant_a_cannot_view_merchant_b_readiness(self, client, db_session):
        """GET /api/campaigns/{id}/readiness with wrong merchant → 403."""
        campaign_b = _create_campaign(
            db_session,
            merchant_id=2,
            slug="gupta-readiness",
        )

        resp = client.get(
            f"/api/campaigns/{campaign_b.id}/readiness",
            headers={"X-Merchant-Id": "1"},
        )
        assert resp.status_code == 403

    def test_merchant_a_cannot_cancel_merchant_b_reservation(self, client, db_session):
        """POST cancel reservation on another merchant's campaign → 403."""
        campaign_b = _create_campaign(
            db_session,
            merchant_id=2,
            slug="gupta-cancel",
            state="APPROVED",
            approved_version=1,
        )
        reservations = _create_reservations(db_session, campaign_b, count=1)

        resp = client.post(
            f"/api/campaigns/{campaign_b.id}/reservations/{reservations[0].id}/cancel",
            headers={"X-Merchant-Id": "1"},
        )
        assert resp.status_code == 403

    def test_merchant_a_cannot_list_merchant_b_reservations(self, client, db_session):
        """GET /api/campaigns/{id}/reservations with wrong merchant → 403."""
        campaign_b = _create_campaign(
            db_session,
            merchant_id=2,
            slug="gupta-list-res",
        )

        resp = client.get(
            f"/api/campaigns/{campaign_b.id}/reservations",
            headers={"X-Merchant-Id": "1"},
        )
        assert resp.status_code == 403

    def test_merchant_b_cannot_submit_payment_for_merchant_a(self, client, db_session):
        """POST /api/payments/mock-event with mismatched merchant → 403."""
        resp = client.post(
            "/api/payments/mock-event",
            json={
                "event_id": str(uuid.uuid4()),
                "merchant_id": 1,
                "amount_paise": 5_000,
                "status": "SUCCESS",
            },
            headers={"X-Merchant-Id": "2"},
        )
        assert resp.status_code == 403

    def test_own_merchant_access_succeeds(self, client, db_session):
        """Merchant A accessing own campaign → 200 (sanity check)."""
        campaign_a = _create_campaign(
            db_session,
            merchant_id=1,
            slug="sharma-own-test",
        )

        resp = client.get(
            f"/api/campaigns/{campaign_a.id}",
            headers={"X-Merchant-Id": "1"},
        )
        assert resp.status_code == 200


# ===========================================================================
# DoD 6: PAYMENT IDEMPOTENCY
# ===========================================================================

class TestPaymentIdempotency:
    """Duplicate event_ids must be ignored — not double-counted."""

    def test_duplicate_event_id_returns_same_record(self, client, db_session):
        """Submitting the same event_id twice must return is_duplicate=True
        with the original record — no second PaymentEvent is created.
        """
        event_id = f"DOD-PAY-{uuid.uuid4().hex[:8]}"
        payload = {
            "event_id": event_id,
            "merchant_id": 1,
            "amount_paise": 5_000,
            "status": "SUCCESS",
        }

        resp1 = client.post("/api/payments/mock-event", json=payload)
        assert resp1.status_code == 200
        data1 = resp1.json()
        assert data1["is_duplicate"] is False

        resp2 = client.post("/api/payments/mock-event", json=payload)
        assert resp2.status_code == 200
        data2 = resp2.json()
        assert data2["is_duplicate"] is True
        assert data2["id"] == data1["id"]
        assert data2["event_id"] == event_id

    def test_no_duplicate_rows_in_db(self, client, db_session):
        """After submitting same event_id 3 times, DB must contain exactly 1 row."""
        event_id = f"DOD-DUP-{uuid.uuid4().hex[:8]}"
        payload = {
            "event_id": event_id,
            "merchant_id": 1,
            "amount_paise": 10_000,
            "status": "SUCCESS",
        }

        for _ in range(3):
            resp = client.post("/api/payments/mock-event", json=payload)
            assert resp.status_code == 200

        count = db_session.query(PaymentEvent).filter(
            PaymentEvent.event_id == event_id
        ).count()
        assert count == 1

    def test_different_event_ids_create_separate_records(self, client, db_session):
        """Distinct event_ids must each create their own PaymentEvent."""
        ids = [f"DOD-UNIQUE-{i}-{uuid.uuid4().hex[:6]}" for i in range(3)]

        for eid in ids:
            resp = client.post(
                "/api/payments/mock-event",
                json={
                    "event_id": eid,
                    "merchant_id": 1,
                    "amount_paise": 5_000,
                    "status": "SUCCESS",
                },
            )
            assert resp.status_code == 200
            assert resp.json()["is_duplicate"] is False

        total = db_session.query(PaymentEvent).count()
        assert total == 3

    def test_reservation_idempotency_key_replay(self, client, db_session):
        """Public storefront reservation: same idempotency_key returns existing voucher."""
        campaign = _create_campaign(
            db_session,
            max_units=50,
            reserved_units=0,
            state="APPROVED",
            approved_version=1,
        )
        idem_key = str(uuid.uuid4())

        payload = {
            "customer_name": "Priya",
            "customer_phone": "9999988888",
            "units": 2,
            "idempotency_key": idem_key,
            "consent": True,
        }

        resp1 = client.post(f"/public/campaigns/{campaign.slug}/reservations", json=payload)
        assert resp1.status_code == 201
        voucher1 = resp1.json()["voucher_code"]

        resp2 = client.post(f"/public/campaigns/{campaign.slug}/reservations", json=payload)
        # Idempotent replay — same voucher, same reservation
        assert resp2.status_code == 201
        assert resp2.json()["voucher_code"] == voucher1
        assert resp2.json()["reservation_id"] == resp1.json()["reservation_id"]
