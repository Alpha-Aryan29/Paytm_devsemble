"""Deterministic computation engine (Pure Python - integer paise, break-even, pricing, readiness)"""

from app.engine.economics import (
    contribution_per_unit,
    break_even_units,
    buffered_target,
    projected_contribution,
    stress_table,
)
from app.engine.readiness import (
    CampaignState,
    GateResult,
    ReadinessReport,
    InvalidStateTransitionError,
    ReadinessGateError,
    evaluate_readiness,
    transition_campaign,
    sync_campaign_state,
    edit_campaign_parameters,
)

from app.engine.ranking import (
    compute_component_scores,
    calculate_rank_score,
    validate_evidence_ids,
    rank_and_validate_opportunities,
    InvalidEvidenceError,
)

from app.engine.production_plan import (
    TaskType,
    ProductionTask,
    ProductionPlan,
    generate_production_plan,
)

__all__ = [
    "contribution_per_unit",
    "break_even_units",
    "buffered_target",
    "projected_contribution",
    "stress_table",
    "CampaignState",
    "GateResult",
    "ReadinessReport",
    "InvalidStateTransitionError",
    "ReadinessGateError",
    "evaluate_readiness",
    "transition_campaign",
    "sync_campaign_state",
    "edit_campaign_parameters",
    "compute_component_scores",
    "calculate_rank_score",
    "validate_evidence_ids",
    "rank_and_validate_opportunities",
    "InvalidEvidenceError",
    "TaskType",
    "ProductionTask",
    "ProductionPlan",
    "generate_production_plan",
]
