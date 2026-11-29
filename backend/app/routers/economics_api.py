from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app.engine.economics import (
    contribution_per_unit,
    break_even_units,
    buffered_target,
    stress_table,
)

router = APIRouter(prefix="/api/economics", tags=["Economics Simulation"])


class SimulateRequest(BaseModel):
    price_paise: int = Field(gt=0, description="Target selling price in integer paise")
    variable_cost_paise: int = Field(gt=0, description="Variable unit cost in integer paise")
    fixed_cost_paise: int = Field(ge=0, description="Fixed overhead cost in integer paise")
    buffer_pct: Optional[float] = Field(default=0.20, ge=0.0, description="Safety buffer fraction (e.g. 0.20)")
    units_list: Optional[List[int]] = Field(default=[10, 18, 25, 45, 60])


class SimulateResponse(BaseModel):
    contribution_paise: int
    break_even_units: int
    buffered_target_units: int
    stress_table: List[Dict[str, Any]]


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
        table = stress_table(
            payload.units_list or [10, 18, 25, 45, 60],
            payload.price_paise,
            payload.variable_cost_paise,
            payload.fixed_cost_paise,
        )

        return SimulateResponse(
            contribution_paise=contrib,
            break_even_units=be,
            buffered_target_units=target,
            stress_table=table,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
