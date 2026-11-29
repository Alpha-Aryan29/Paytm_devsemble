import pytest
from app.engine.readiness import (
    CampaignState,
    InvalidStateTransitionError,
    evaluate_readiness,
    transition_campaign,
    sync_campaign_state,
    edit_campaign_parameters,
)
from app.models.entities import (
    Merchant,
    Campaign,
    Reservation,
    hash_password,
)


def make_test_merchant(capacity_per_day=50, budget_paise=2000000):
    return Merchant(
        id=1,
        name="Sharma Print Studio",
        email="sharma@printstudio.com",
        hashed_password=hash_password("sharma123"),
        capabilities=["printer", "design_skill"],
        capacity_per_day=capacity_per_day,  # 50 shirts/day
        budget_paise=budget_paise,          # ₹20,000 (2,000,000 paise)
    )


def make_test_campaign(
    target_price=49900,
    cost_price=22000,
    fixed_cost=500000,
    costs_verified=True,
    version=1,
    state=CampaignState.DRAFT.value,
):
    return Campaign(
        id=10,
        merchant_id=1,
        title="College Fest T-Shirt Flash Offer",
        slug="college-fest-tshirt-flash",
        item_name="Bio-Wash Fest T-Shirt",
        version=version,
        state=state,
        base_price_paise=59900,
        target_price_paise=target_price,   # ₹499.00
        cost_price_paise=cost_price,       # ₹220.00
        fixed_cost_paise=fixed_cost,       # ₹5,000.00
        costs_verified=costs_verified,
        min_units=18,
        max_units=100,
        production_days=1,
    )


def make_reservations(units_count, status="CONFIRMED"):
    return [
        Reservation(
            id=1,
            campaign_id=10,
            merchant_id=1,
            customer_name="Student Coordinator",
            customer_phone="9876543210",
            units_reserved=units_count,
            deposit_paid_paise=5000 * units_count,
            idempotency_key="res-test-key-1",
            voucher_code="VOUCH-TEST-1",
            status=status,
        )
    ]


# ---------------------------------------------------------------------------
# Readiness Gates Tests
# ---------------------------------------------------------------------------

def test_all_five_gates_pass():
    merchant = make_test_merchant()
    # break-even = 18, buffered target (20%) = 22 units
    campaign = make_test_campaign(costs_verified=True)
    # 25 confirmed units: >= 22 (demand pass), <= 50 (capacity pass)
    # required cash: 500000 + (25 * 22000) = 1,050,000 <= 2,000,000 (cash pass)
    reservations = make_reservations(25)

    report = evaluate_readiness(campaign, reservations, merchant)
    assert report.is_ready is True
    assert report.readiness_score == 100
    assert report.gates["positive_margin"].passed is True
    assert report.gates["demand"].passed is True
    assert report.gates["cash"].passed is True
    assert report.gates["costs_verified"].passed is True
    assert report.gates["capacity"].passed is True


def test_capacity_block_60_reserved_capacity_50():
    """Specific prompt requirement:

    '60 reserved but capacity 50 → blocked'
    """
    merchant = make_test_merchant(capacity_per_day=50)
    campaign = make_test_campaign(costs_verified=True)
    # 60 units reserved exceeds 50 capacity
    reservations = make_reservations(60)

    report = evaluate_readiness(campaign, reservations, merchant)
    assert report.is_ready is False
    assert report.gates["capacity"].passed is False
    assert "exceeds merchant capacity" in report.gates["capacity"].reason
    assert report.readiness_score < 100


def test_demand_gate_insufficient_reservations():
    merchant = make_test_merchant()
    campaign = make_test_campaign(costs_verified=True)
    # Only 10 reserved; buffered target is 22
    reservations = make_reservations(10)

    report = evaluate_readiness(campaign, reservations, merchant)
    assert report.is_ready is False
    assert report.gates["demand"].passed is False
    assert "Confirmed units (10) < buffered target (22)" in report.gates["demand"].reason


def test_cash_gate_exceeds_merchant_budget():
    # Budget of only ₹5,000 (500,000 paise)
    merchant = make_test_merchant(budget_paise=500000)
    # Fixed cost ₹5,000 + 22 * ₹220 = ₹9,840 (984,000 paise) -> exceeds budget
    campaign = make_test_campaign(fixed_cost=500000, cost_price=22000, costs_verified=True)
    reservations = make_reservations(22)

    report = evaluate_readiness(campaign, reservations, merchant)
    assert report.is_ready is False
    assert report.gates["cash"].passed is False
    assert "exceeds merchant budget" in report.gates["cash"].reason


def test_costs_not_verified_gate_fails():
    merchant = make_test_merchant()
    campaign = make_test_campaign(costs_verified=False)
    reservations = make_reservations(25)

    report = evaluate_readiness(campaign, reservations, merchant)
    assert report.is_ready is False
    assert report.gates["costs_verified"].passed is False


def test_positive_margin_gate_fails():
    merchant = make_test_merchant()
    # Price lower than variable cost
    campaign = make_test_campaign(target_price=20000, cost_price=22000, costs_verified=True)
    reservations = make_reservations(25)

    report = evaluate_readiness(campaign, reservations, merchant)
    assert report.is_ready is False
    assert report.gates["positive_margin"].passed is False


# ---------------------------------------------------------------------------
# State Machine Transitions & Invalidation Tests
# ---------------------------------------------------------------------------

def test_full_happy_path_state_transitions():
    merchant = make_test_merchant()
    campaign = make_test_campaign(costs_verified=True)
    reservations = make_reservations(25)

    # DRAFT -> VALIDATING
    assert campaign.state == CampaignState.DRAFT.value
    transition_campaign(campaign, CampaignState.VALIDATING, reservations, merchant)
    assert campaign.state == CampaignState.VALIDATING.value

    # VALIDATING -> READY
    transition_campaign(campaign, CampaignState.READY, reservations, merchant)
    assert campaign.state == CampaignState.READY.value

    # READY -> APPROVED
    transition_campaign(campaign, CampaignState.APPROVED, reservations, merchant)
    assert campaign.state == CampaignState.APPROVED.value
    assert campaign.approved_version == campaign.version

    # APPROVED -> IN_PRODUCTION
    transition_campaign(campaign, CampaignState.IN_PRODUCTION, reservations, merchant)
    assert campaign.state == CampaignState.IN_PRODUCTION.value

    # IN_PRODUCTION -> FULFILLED
    transition_campaign(campaign, CampaignState.FULFILLED, reservations, merchant)
    assert campaign.state == CampaignState.FULFILLED.value


def test_paused_and_cancelled_transitions():
    merchant = make_test_merchant()
    campaign = make_test_campaign()
    reservations = []

    # DRAFT -> VALIDATING
    transition_campaign(campaign, CampaignState.VALIDATING, reservations, merchant)
    
    # VALIDATING -> PAUSED
    transition_campaign(campaign, CampaignState.PAUSED, reservations, merchant)
    assert campaign.state == CampaignState.PAUSED.value

    # PAUSED -> VALIDATING
    transition_campaign(campaign, CampaignState.VALIDATING, reservations, merchant)
    assert campaign.state == CampaignState.VALIDATING.value

    # VALIDATING -> CANCELLED
    transition_campaign(campaign, CampaignState.CANCELLED, reservations, merchant)
    assert campaign.state == CampaignState.CANCELLED.value

    # Terminal CANCELLED cannot transition anywhere
    with pytest.raises(InvalidStateTransitionError):
        transition_campaign(campaign, CampaignState.DRAFT, reservations, merchant)


def test_illegal_skip_transitions_rejected():
    merchant = make_test_merchant()
    campaign = make_test_campaign()
    reservations = make_reservations(25)

    # Cannot skip from DRAFT directly to APPROVED
    with pytest.raises(InvalidStateTransitionError):
        transition_campaign(campaign, CampaignState.APPROVED, reservations, merchant)

    # Cannot skip from DRAFT directly to IN_PRODUCTION
    with pytest.raises(InvalidStateTransitionError):
        transition_campaign(campaign, CampaignState.IN_PRODUCTION, reservations, merchant)

    # Cannot skip from VALIDATING directly to IN_PRODUCTION
    transition_campaign(campaign, CampaignState.VALIDATING, reservations, merchant)
    with pytest.raises(InvalidStateTransitionError):
        transition_campaign(campaign, CampaignState.IN_PRODUCTION, reservations, merchant)


def test_transition_to_ready_blocked_when_gates_fail():
    merchant = make_test_merchant(capacity_per_day=50)
    campaign = make_test_campaign(costs_verified=True)
    transition_campaign(campaign, CampaignState.VALIDATING, [], merchant)

    # Blocked by 60 reserved exceeding 50 capacity
    reservations_60 = make_reservations(60)
    with pytest.raises(InvalidStateTransitionError, match="readiness gates failed"):
        transition_campaign(campaign, CampaignState.READY, reservations_60, merchant)


def test_state_regression_from_approved_when_capacity_breached():
    """If campaign is APPROVED and later reservations jump to 60 (exceeding 50 capacity),

    sync_campaign_state must regress state to VALIDATING and revoke approved_version.
    """
    merchant = make_test_merchant(capacity_per_day=50)
    campaign = make_test_campaign(costs_verified=True)
    reservations_25 = make_reservations(25)

    # Move to APPROVED
    transition_campaign(campaign, CampaignState.VALIDATING, reservations_25, merchant)
    transition_campaign(campaign, CampaignState.READY, reservations_25, merchant)
    transition_campaign(campaign, CampaignState.APPROVED, reservations_25, merchant)
    assert campaign.state == CampaignState.APPROVED.value
    assert campaign.approved_version == 1

    # Now demand surges to 60 units (capacity breached!)
    reservations_60 = make_reservations(60)
    new_state = sync_campaign_state(campaign, reservations_60, merchant)

    assert new_state == CampaignState.VALIDATING
    assert campaign.state == CampaignState.VALIDATING.value
    assert campaign.approved_version is None


def test_version_bump_and_approval_invalidation_on_edit():
    """Editing price/cost/capacity bumps campaign.version, invalidates approval,

    and regresses state from APPROVED to VALIDATING.
    """
    merchant = make_test_merchant()
    campaign = make_test_campaign(costs_verified=True)
    reservations = make_reservations(25)

    transition_campaign(campaign, CampaignState.VALIDATING, reservations, merchant)
    transition_campaign(campaign, CampaignState.READY, reservations, merchant)
    transition_campaign(campaign, CampaignState.APPROVED, reservations, merchant)
    assert campaign.version == 1
    assert campaign.approved_version == 1

    # Edit target price
    new_version = edit_campaign_parameters(campaign, target_price_paise=47900)
    assert new_version == 2
    assert campaign.version == 2
    assert campaign.approved_version is None
    assert campaign.state == CampaignState.VALIDATING.value

    # Attempting to move to IN_PRODUCTION without re-approval must fail
    with pytest.raises(InvalidStateTransitionError):
        transition_campaign(campaign, CampaignState.IN_PRODUCTION, reservations, merchant)
