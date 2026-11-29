"""MITRA Deterministic Production Plan Generator.

Hard Rule #2: Pure Python. LLM must NEVER compute or generate production tasks.
Hard Rule #1: All money stored and computed as integer paise.

From an approved LaunchPlan snapshot, generates a concrete task schedule:
  1. ORDER_BLANKS   – procure blank garments / raw material
  2. DESIGN_PROOF   – finalize print-ready artwork
  3. PRINT_BATCH_N  – production batches sized to capacity_per_day
  4. QC             – quality check the full run
  5. PICKUP_READY   – packed and ready for customer collection / delivery
"""

import math
from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import Enum
from typing import Any, List, Optional


class TaskType(str, Enum):
    ORDER_BLANKS = "ORDER_BLANKS"
    DESIGN_PROOF = "DESIGN_PROOF"
    PRINT_BATCH = "PRINT_BATCH"
    QC = "QC"
    PICKUP_READY = "PICKUP_READY"


@dataclass
class ProductionTask:
    task_type: str
    label: str
    start_date: date
    end_date: date
    units: int  # units handled in this task (0 for non-unit tasks)
    batch_number: Optional[int] = None
    details: str = ""


@dataclass
class ProductionPlan:
    campaign_id: int
    total_units: int
    capacity_per_day: int
    total_batches: int
    production_days: int  # actual print days (excluding ORDER_BLANKS, DESIGN_PROOF, QC, PICKUP)
    total_calendar_days: int  # end-to-end from first task to last
    start_date: date
    end_date: date
    tasks: List[ProductionTask] = field(default_factory=list)
    unit_cost_paise_snapshot: int = 0
    total_material_cost_paise: int = 0  # units * unit_cost_paise


def _get_val(obj: Any, key: str, default: Any = None) -> Any:
    """Access attributes from SQLAlchemy models, Pydantic objects, or dicts."""
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def generate_production_plan(
    campaign: Any,
    launch_plan: Any,
    merchant: Any,
    start_date: Optional[date] = None,
) -> ProductionPlan:
    """Generate a deterministic production task schedule from an approved launch snapshot.

    Args:
        campaign: Campaign model/dict with id, reserved_units, production_days.
        launch_plan: LaunchPlan model/dict with capacity_snapshot, unit_cost_paise_snapshot.
        merchant: Merchant model/dict with capacity_per_day (fallback if snapshot missing).
        start_date: When production begins. Defaults to today.

    Returns:
        ProductionPlan with ordered tasks and calendar dates.

    Raises:
        ValueError: If launch_plan is not approved or inputs are invalid.
    """
    # Validate approval
    is_approved = _get_val(launch_plan, "is_approved", False)
    if not is_approved:
        raise ValueError("Cannot generate production plan: LaunchPlan is not approved.")

    # Extract parameters
    campaign_id = _get_val(campaign, "id", 0)
    total_units = _get_val(campaign, "reserved_units", 0)
    if total_units <= 0:
        raise ValueError("Cannot generate production plan: no reserved units.")

    capacity_per_day = _get_val(launch_plan, "capacity_snapshot", None)
    if capacity_per_day is None or capacity_per_day <= 0:
        # Fallback to merchant capacity
        capacity_per_day = _get_val(merchant, "capacity_per_day", 50)
    if capacity_per_day <= 0:
        raise ValueError("Capacity per day must be positive.")

    unit_cost_paise = _get_val(launch_plan, "unit_cost_paise_snapshot", 0) or 0
    if not isinstance(unit_cost_paise, int):
        raise TypeError("Unit cost must be integer paise.")

    if start_date is None:
        start_date = date.today()

    # Build tasks
    tasks: List[ProductionTask] = []
    current_date = start_date

    # --- Task 1: ORDER_BLANKS (1 day) ---
    tasks.append(ProductionTask(
        task_type=TaskType.ORDER_BLANKS.value,
        label="Order blank garments / raw materials",
        start_date=current_date,
        end_date=current_date,
        units=total_units,
        details=f"Procure {total_units} units of blank stock",
    ))
    current_date += timedelta(days=1)

    # --- Task 2: DESIGN_PROOF (1 day) ---
    tasks.append(ProductionTask(
        task_type=TaskType.DESIGN_PROOF.value,
        label="Finalize design proof",
        start_date=current_date,
        end_date=current_date,
        units=0,
        details="Approve print-ready artwork with merchant",
    ))
    current_date += timedelta(days=1)

    # --- Tasks 3..N: PRINT_BATCH (sized to capacity_per_day) ---
    num_batches = math.ceil(total_units / capacity_per_day)
    remaining = total_units

    for batch_num in range(1, num_batches + 1):
        batch_size = min(remaining, capacity_per_day)
        tasks.append(ProductionTask(
            task_type=TaskType.PRINT_BATCH.value,
            label=f"Print batch {batch_num}/{num_batches}",
            start_date=current_date,
            end_date=current_date,
            units=batch_size,
            batch_number=batch_num,
            details=f"Print {batch_size} units (batch {batch_num} of {num_batches})",
        ))
        remaining -= batch_size
        current_date += timedelta(days=1)

    print_days = num_batches  # actual production days used for printing

    # --- Task N+1: QC (1 day) ---
    tasks.append(ProductionTask(
        task_type=TaskType.QC.value,
        label="Quality check",
        start_date=current_date,
        end_date=current_date,
        units=total_units,
        details=f"Inspect all {total_units} units for defects",
    ))
    current_date += timedelta(days=1)

    # --- Task N+2: PICKUP_READY (1 day) ---
    tasks.append(ProductionTask(
        task_type=TaskType.PICKUP_READY.value,
        label="Pickup ready",
        start_date=current_date,
        end_date=current_date,
        units=total_units,
        details=f"Pack and stage {total_units} units for collection / delivery",
    ))

    end_date = current_date
    total_calendar_days = (end_date - start_date).days + 1  # inclusive

    # Money in integer paise (Rule #1)
    total_material_cost_paise = total_units * unit_cost_paise

    return ProductionPlan(
        campaign_id=campaign_id,
        total_units=total_units,
        capacity_per_day=capacity_per_day,
        total_batches=num_batches,
        production_days=print_days,
        total_calendar_days=total_calendar_days,
        start_date=start_date,
        end_date=end_date,
        tasks=tasks,
        unit_cost_paise_snapshot=unit_cost_paise,
        total_material_cost_paise=total_material_cost_paise,
    )
