from datetime import date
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
    insights: Optional["OpportunityInsights"] = None


class OpportunityInsights(BaseModel):
    """Deterministic X-RAY extras (engine/demand_quality.py, engine/event_dates.py)."""
    total_mentions: int
    unique_requesters: int
    repeat_mentions: int
    event_date: Optional[date] = None
    event_units: Optional[int] = None  # units asked for by the enquiries naming this date
    other_event_dates: List[date] = []
    suggested_cutoff: Optional[date] = None
    cutoff_feasible: Optional[bool] = None
    cutoff_note: Optional[str] = None


class GenerateOpportunitiesRequest(BaseModel):
    merchant_id: int
    min_confidence: Optional[float] = 0.40


class GenerateOpportunitiesResponse(BaseModel):
    merchant_id: int
    opportunities: List[RankedOpportunity]
    total_signals_evaluated: int
    signals_clustered: int
    noise_signals_filtered: int


class ImportWhatsAppRequest(BaseModel):
    merchant_id: int
    filename: Optional[str] = Field(default=None, max_length=255)
    text: Optional[str] = Field(default=None, max_length=500_000, description="Contents of a WhatsApp chat export (.txt)")
    use_demo: bool = Field(default=False, description="Import the bundled sample chat (data/demo_whatsapp_chat.txt)")


class ImportVoiceRequest(BaseModel):
    merchant_id: int
    audio_base64: Optional[str] = Field(default=None, max_length=12_000_000)
    mime_type: str = Field(default="audio/webm", max_length=100)
    use_demo: bool = False


class ImportedSignal(BaseModel):
    id: int
    source: str
    raw_text: str


class ImportResult(BaseModel):
    source: str
    messages_found: int
    created: List[ImportedSignal]
    skipped_duplicates: int
    transcript: Optional[str] = None
    engine: Optional[str] = None
    used_fallback: bool = False
    note: Optional[str] = None


RankedOpportunity.model_rebuild()
