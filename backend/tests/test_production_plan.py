"""Tests for engine/production_plan.py — deterministic production task generation.

Hard Rule #8: Write pytest tests for any logic in engine/.
"""

import math
from datetime import date, timedelta

import pytest

from app.engine.production_plan import (
    ProductionPlan,
    ProductionTask,
    TaskType,
    generate_production_plan,
)


# ---------------------------------------------------------------------------
# Helpers — lightweight dicts that look like SQLAlchemy models to _get_val()
# ---------------------------------------------------------------------------

def _campaign(reserved_units=30, production_days=3, campaign_id=1):
    return {
        "id": campaign_id,
        "reserved_units": reserved_units,
        "production_days": production_days,
    }


def _launch_plan(
    is_approved=True,
    capacity_snapshot=50,
    unit_cost_paise_snapshot=22000,
):
    return {
        "is_approved": is_approved,
        "capacity_snapshot": capacity_snapshot,
        "unit_cost_paise_snapshot": unit_cost_paise_snapshot,
    }


def _merchant(capacity_per_day=50):
    return {"capacity_per_day": capacity_per_day}


# ---------------------------------------------------------------------------
# Happy-path tests
# ---------------------------------------------------------------------------

class TestProductionPlanGeneration:
    """Core generation logic."""

    def test_basic_plan_30_units_capacity_50(self):
        """30 units, capacity 50/day → 1 print batch."""
        plan = generate_production_plan(
            campaign=_campaign(reserved_units=30),
            launch_plan=_launch_plan(capacity_snapshot=50),
            merchant=_merchant(),
            start_date=date(2025, 3, 1),
        )

        assert plan.campaign_id == 1
        assert plan.total_units == 30
        assert plan.capacity_per_day == 50
        assert plan.total_batches == 1
        assert plan.production_days == 1  # 1 print batch

        # Tasks: ORDER_BLANKS, DESIGN_PROOF, PRINT_BATCH, QC, PICKUP_READY
        assert len(plan.tasks) == 5
        types = [t.task_type for t in plan.tasks]
        assert types == [
            TaskType.ORDER_BLANKS.value,
            TaskType.DESIGN_PROOF.value,
            TaskType.PRINT_BATCH.value,
            TaskType.QC.value,
            TaskType.PICKUP_READY.value,
        ]

        # Calendar: 5 days total (1+1+1+1+1)
        assert plan.total_calendar_days == 5
        assert plan.start_date == date(2025, 3, 1)
        assert plan.end_date == date(2025, 3, 5)

    def test_multiple_batches_120_units_capacity_50(self):
        """120 units, capacity 50/day → ceil(120/50) = 3 batches."""
        plan = generate_production_plan(
            campaign=_campaign(reserved_units=120),
            launch_plan=_launch_plan(capacity_snapshot=50),
            merchant=_merchant(),
            start_date=date(2025, 6, 10),
        )

        assert plan.total_units == 120
        assert plan.total_batches == 3
        assert plan.production_days == 3

        # 3 print batches: 50, 50, 20
        print_tasks = [t for t in plan.tasks if t.task_type == TaskType.PRINT_BATCH.value]
        assert len(print_tasks) == 3
        assert print_tasks[0].units == 50
        assert print_tasks[0].batch_number == 1
        assert print_tasks[1].units == 50
        assert print_tasks[1].batch_number == 2
        assert print_tasks[2].units == 20
        assert print_tasks[2].batch_number == 3

        # Sum of batch units == total
        assert sum(t.units for t in print_tasks) == 120

        # Total tasks: ORDER(1) + DESIGN(1) + PRINT(3) + QC(1) + PICKUP(1) = 7
        assert len(plan.tasks) == 7
        # Calendar days: 7
        assert plan.total_calendar_days == 7

    def test_exact_capacity_boundary(self):
        """50 units, capacity 50/day → exactly 1 batch."""
        plan = generate_production_plan(
            campaign=_campaign(reserved_units=50),
            launch_plan=_launch_plan(capacity_snapshot=50),
            merchant=_merchant(),
            start_date=date(2025, 1, 1),
        )
        assert plan.total_batches == 1
        print_tasks = [t for t in plan.tasks if t.task_type == TaskType.PRINT_BATCH.value]
        assert len(print_tasks) == 1
        assert print_tasks[0].units == 50

    def test_51_units_needs_2_batches(self):
        """51 units, capacity 50/day → 2 batches (50 + 1)."""
        plan = generate_production_plan(
            campaign=_campaign(reserved_units=51),
            launch_plan=_launch_plan(capacity_snapshot=50),
            merchant=_merchant(),
            start_date=date(2025, 1, 1),
        )
        assert plan.total_batches == 2
        print_tasks = [t for t in plan.tasks if t.task_type == TaskType.PRINT_BATCH.value]
        assert print_tasks[0].units == 50
        assert print_tasks[1].units == 1

    def test_dates_are_sequential_no_gaps(self):
        """Each task should start one day after the previous task ends."""
        plan = generate_production_plan(
            campaign=_campaign(reserved_units=100),
            launch_plan=_launch_plan(capacity_snapshot=40),
            merchant=_merchant(),
            start_date=date(2025, 4, 1),
        )
        # ceil(100/40) = 3 batches → 3+4 overhead = 7 tasks
        assert len(plan.tasks) == 7
        for i in range(1, len(plan.tasks)):
            assert plan.tasks[i].start_date == plan.tasks[i - 1].end_date + timedelta(days=1)


class TestProductionPlanMoney:
    """Integer paise cost calculations (Hard Rule #1)."""

    def test_total_material_cost_paise(self):
        plan = generate_production_plan(
            campaign=_campaign(reserved_units=30),
            launch_plan=_launch_plan(unit_cost_paise_snapshot=22000, capacity_snapshot=50),
            merchant=_merchant(),
            start_date=date(2025, 1, 1),
        )
        # 30 * 22000 = 660000 paise = ₹6,600
        assert plan.unit_cost_paise_snapshot == 22000
        assert plan.total_material_cost_paise == 660000

    def test_zero_unit_cost(self):
        plan = generate_production_plan(
            campaign=_campaign(reserved_units=10),
            launch_plan=_launch_plan(unit_cost_paise_snapshot=0, capacity_snapshot=50),
            merchant=_merchant(),
            start_date=date(2025, 1, 1),
        )
        assert plan.total_material_cost_paise == 0

    def test_large_unit_cost_no_overflow(self):
        """₹999 cost × 500 units = ₹4,99,500 = 49950000 paise — still integer."""
        plan = generate_production_plan(
            campaign=_campaign(reserved_units=500),
            launch_plan=_launch_plan(unit_cost_paise_snapshot=99900, capacity_snapshot=100),
            merchant=_merchant(capacity_per_day=100),
            start_date=date(2025, 1, 1),
        )
        assert plan.total_material_cost_paise == 500 * 99900
        assert isinstance(plan.total_material_cost_paise, int)


class TestProductionPlanEdgeCasesAndErrors:
    """Validation and edge-case handling."""

    def test_unapproved_launch_plan_raises(self):
        with pytest.raises(ValueError, match="not approved"):
            generate_production_plan(
                campaign=_campaign(reserved_units=30),
                launch_plan=_launch_plan(is_approved=False),
                merchant=_merchant(),
            )

    def test_zero_reserved_units_raises(self):
        with pytest.raises(ValueError, match="no reserved units"):
            generate_production_plan(
                campaign=_campaign(reserved_units=0),
                launch_plan=_launch_plan(),
                merchant=_merchant(),
            )

    def test_negative_reserved_units_raises(self):
        with pytest.raises(ValueError, match="no reserved units"):
            generate_production_plan(
                campaign=_campaign(reserved_units=-5),
                launch_plan=_launch_plan(),
                merchant=_merchant(),
            )

    def test_zero_capacity_fallback_to_merchant(self):
        """If capacity_snapshot is 0, falls back to merchant.capacity_per_day."""
        plan = generate_production_plan(
            campaign=_campaign(reserved_units=10),
            launch_plan=_launch_plan(capacity_snapshot=0),
            merchant=_merchant(capacity_per_day=25),
            start_date=date(2025, 1, 1),
        )
        assert plan.capacity_per_day == 25

    def test_none_capacity_fallback_to_merchant(self):
        plan = generate_production_plan(
            campaign=_campaign(reserved_units=10),
            launch_plan=_launch_plan(capacity_snapshot=None),
            merchant=_merchant(capacity_per_day=20),
            start_date=date(2025, 1, 1),
        )
        assert plan.capacity_per_day == 20

    def test_default_start_date_is_today(self):
        plan = generate_production_plan(
            campaign=_campaign(reserved_units=5),
            launch_plan=_launch_plan(capacity_snapshot=50),
            merchant=_merchant(),
        )
        assert plan.start_date == date.today()

    def test_single_unit(self):
        """Edge: 1 unit should produce exactly 1 batch of 1."""
        plan = generate_production_plan(
            campaign=_campaign(reserved_units=1),
            launch_plan=_launch_plan(capacity_snapshot=50),
            merchant=_merchant(),
            start_date=date(2025, 7, 1),
        )
        assert plan.total_batches == 1
        assert plan.total_units == 1
        print_tasks = [t for t in plan.tasks if t.task_type == TaskType.PRINT_BATCH.value]
        assert print_tasks[0].units == 1
