"""The reset demo state must reproduce the pitch's reference numbers exactly."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.demo_data import SEED_RESERVED_UNITS, seed_demo
from app.engine.readiness import evaluate_readiness
from app.models.entities import DemandSignal, Opportunity, PaymentEvent, Reservation


@pytest.fixture
def demo():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    campaign = seed_demo(db)
    yield db, campaign
    db.close()
    engine.dispose()


def _report(db, campaign, extra_units=0):
    res = db.query(Reservation).filter_by(campaign_id=campaign.id).all()
    if extra_units:
        res = res + [{"status": "CONFIRMED", "units_reserved": extra_units}]
    return evaluate_readiness(campaign, res, campaign.merchant)


def test_reference_economics(demo):
    db, c = demo
    r = _report(db, c)
    assert r.unit_contribution_paise == 27_900
    assert r.break_even_units == 18
    assert r.buffered_target_units == 22
    assert r.capacity_units == 50


def test_reset_state_counts_are_consistent(demo):
    db, c = demo
    rows = db.query(Reservation).filter_by(campaign_id=c.id).all()
    assert sum(r.units_reserved for r in rows) == c.reserved_units == SEED_RESERVED_UNITS == 58
    assert db.query(PaymentEvent).count() == len(rows)
    assert c.state == "VALIDATING"


def test_demo_booking_of_two_blocks_on_capacity_then_deadline_fixes_it(demo):
    db, c = demo
    blocked = _report(db, c, extra_units=2)  # "Naya booking: 2 T-shirt, ₹998"
    assert blocked.confirmed_units == 60
    assert not blocked.is_ready
    assert [n for n, g in blocked.gates.items() if not g.passed] == ["capacity"]
    assert blocked.gates["capacity"].details["suggested_production_days"] == 2

    c.production_days = 2
    ready = _report(db, c, extra_units=2)
    assert ready.is_ready
    assert ready.projected_margin_paise == 1_174_000  # ₹11,740


def test_seed_sizes_sum_to_supplier_mix(demo):
    db, c = demo
    totals = {}
    for r in db.query(Reservation).filter_by(campaign_id=c.id):
        assert sum(r.sizes.values()) == r.units_reserved
        if r.line_items:
            assert len(r.line_items) == r.units_reserved
        for size, n in r.sizes.items():
            totals[size] = totals.get(size, 0) + n
    # + the live demo's 2 x M booking = S 10 / M 20 / L 20 / XL 10
    assert totals == {"S": 10, "M": 18, "L": 20, "XL": 10}
    assert all(r.status == "CONFIRMED" for r in db.query(Reservation))


def test_opportunity_evidence_ids_exist(demo):
    db, _ = demo
    ids = {s.id for s in db.query(DemandSignal).all()}
    opps = db.query(Opportunity).all()
    assert opps
    for o in opps:
        assert o.evidence_signal_ids and set(o.evidence_signal_ids) <= ids
