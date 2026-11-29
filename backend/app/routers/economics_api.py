from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app.engine.economics import (
    contribution_per_unit,
    break_even_units,
    buffered_target,
    fulfilled_after_cancellations,
    profit_curve,
    reservations_needed,
    stress_table,
)

router = APIRouter(prefix="/api/economics", tags=["Economics Simulation"])


class SimulateRequest(BaseModel):
    price_paise: int = Field(gt=0, description="Target selling price in integer paise")
    variable_cost_paise: int = Field(gt=0, description="Variable unit cost in integer paise")
    fixed_cost_paise: int = Field(ge=0, description="Fixed overhead cost in integer paise")
    buffer_pct: Optional[float] = Field(default=0.20, ge=0.0, description="Safety buffer fraction (e.g. 0.20)")
    units_list: Optional[List[int]] = Field(default=[10, 18, 25, 45, 60])
    cancellation_pct: int = Field(default=0, ge=0, le=90, description="Whole-percent of reservations expected to cancel")
    curve_max_units: Optional[int] = Field(default=None, ge=1, le=5000, description="X-axis max for the profit curve")


class SimulateResponse(BaseModel):
    contribution_paise: int
    break_even_units: int
    buffered_target_units: int
    stress_table: List[Dict[str, Any]]
    cancellation_pct: int = 0
    # Reservations to collect so that, after cancellations, fulfilled units reach the target.
    reservations_for_break_even: int = 0
    reservations_for_target: int = 0
    curve: List[Dict[str, int]] = []


@router.post("/simulate", response_model=SimulateResponse)
def simulate_economics(payload: SimulateRequest):
    """Pure Python deterministic simulation endpoint powering live Launch Studio calculations.

    Hard Rule #1: All money in integer paise.
    Hard Rule #2: Pure Python engine calculation.
    """
    try:
        contrib = contribution_per_unit(payload.price_paise, payload.variable_cost_paise)
        be = break_even_units(payload.fixed_cost_paise, contrib)
        target = buffered_target(be, 0.20 if payload.buffer_pct is None else payload.buffer_pct)
        units_list = payload.units_list or [10, 18, 25, 45, 60]
        table = stress_table(
            units_list,
            payload.price_paise,
            payload.variable_cost_paise,
            payload.fixed_cost_paise,
        )
        pct = payload.cancellation_pct
        for row in table:
            fulfilled = fulfilled_after_cancellations(row["units"], pct)
            row["fulfilled_units"] = fulfilled
            row["net_after_cancellations_paise"] = fulfilled * contrib - payload.fixed_cost_paise

        res_target = reservations_needed(target, pct)
        curve_max = payload.curve_max_units or max(60, res_target * 2, max(units_list))

        return SimulateResponse(
            contribution_paise=contrib,
            break_even_units=be,
            buffered_target_units=target,
            stress_table=table,
            cancellation_pct=pct,
            reservations_for_break_even=reservations_needed(be, pct),
            reservations_for_target=res_target,
            curve=profit_curve(curve_max, payload.price_paise, payload.variable_cost_paise,
                               payload.fixed_cost_paise, pct),
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
