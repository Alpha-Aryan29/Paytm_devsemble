from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class ScoreBreakdown(BaseModel):
    demand: float = Field(ge=0.0, le=1.0, description="0.30 weight: Total units & signal volume")
    capability: float = Field(ge=0.0, le=1.0, description="0.25 weight: Match with merchant printing/design skills")
    economics: float = Field(ge=0.0, le=1.0, description="0.20 weight: Estimated unit contribution and margin viability")
    capacity: float = Field(ge=0.0, le=1.0, description="0.15 weight: Alignment with merchant daily production capacity")
    timing: float = Field(ge=0.0, le=1.0, description="0.10 weight: Fest proximity, deadlines and turnaround")


class RankedOpportunity(BaseModel):
    id: Optional[int] = None
    merchant_id: int
    title: str
    description: Optional[str] = None
    demand_summary: Optional[str] = None
    product_category: str
    estimated_units: int
    evidence_signal_ids: List[int]
    confidence_score: int = Field(ge=0, le=100)
    rank_score: float = Field(ge=0.0, le=1.0)
    score_breakdown: ScoreBreakdown
    status: str = "IDENTIFIED"


class GenerateOpportunitiesRequest(BaseModel):
    merchant_id: int
    min_confidence: Optional[float] = 0.40


class GenerateOpportunitiesResponse(BaseModel):
    merchant_id: int
    opportunities: List[RankedOpportunity]
    total_signals_evaluated: int
    signals_clustered: int
    noise_signals_filtered: int
