"""MITRA Pure Deterministic Opportunity Ranking Engine.

Hard Rule #2: Financial computation and ranking live here as pure Python.
Hard Rule #3: Reject any opportunity referencing nonexistent evidence IDs.
"""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Set
from sqlalchemy.orm import Session

from app.models.entities import DemandSignal, Merchant
from app.schemas.opportunity import RankedOpportunity, ScoreBreakdown


class InvalidEvidenceError(Exception):
    """Raised when an opportunity references evidence IDs that do not exist in the database."""
    pass


# Capability requirements mapping per category
CATEGORY_CAPABILITIES = {
    "t_shirt": ["printer", "design_skill", "screen_printing"],
    "hoodie": ["printer", "embroidery", "design_skill"],
    "mug": ["printer", "sublimation"],
}

# Standard economics margin estimates per product category (pure integer reference)
CATEGORY_MARGIN_PROFILES = {
    "t_shirt": 0.88,  # High volume, strong 56% gross margin
    "hoodie": 0.72,   # Higher ticket size, moderate margin
    "mug": 0.65,      # Lower ticket, steady margin
}

CATEGORY_TIMING_PROFILES = {
    "t_shirt": 0.95,  # Peak college fest season
    "hoodie": 0.80,   # Winter cycle
    "mug": 0.70,      # Year-round gifting
}


def compute_component_scores(
    product_category: str,
    estimated_units: int,
    signal_count: int,
    merchant_capabilities: List[str],
    merchant_capacity_per_day: int,
) -> ScoreBreakdown:
    """Compute normalized 0-1 component scores deterministically:

    score = 0.30 demand + 0.25 capability + 0.20 economics + 0.15 capacity + 0.10 timing
    """
    # 1. Demand component (0.30): based on signal count (weight 0.6) and total units (weight 0.4)
    sig_factor = min(1.0, signal_count / 15.0)
    units_factor = min(1.0, estimated_units / 400.0)
    demand = round(0.6 * sig_factor + 0.4 * units_factor, 4)

    # 2. Capability component (0.25): match with merchant skills
    required = CATEGORY_CAPABILITIES.get(product_category, ["printer"])
    norm_merchant_caps = [c.lower().strip() for c in merchant_capabilities] if merchant_capabilities else []
    
    if not required:
        capability = 0.5
    else:
        matched = sum(1 for req in required if req in norm_merchant_caps)
        # Give base credit if generic "printer" is present
        capability = round(min(1.0, max(0.2, matched / len(required))), 4)

    # 3. Economics component (0.20): category contribution profile
    economics = CATEGORY_MARGIN_PROFILES.get(product_category, 0.50)

    # 4. Capacity component (0.15): alignment with merchant daily capacity
    cap_per_day = max(1, merchant_capacity_per_day)
    # Assumed typical 5-day delivery window
    five_day_cap = cap_per_day * 5
    if estimated_units <= 0:
        capacity = 0.2
    elif estimated_units <= five_day_cap:
        # Fits comfortably
        capacity = 0.90
    elif estimated_units <= five_day_cap * 1.5:
        # Feasible with slight overtime
        capacity = 0.70
    else:
        # Stretches capacity
        capacity = 0.45

    # 5. Timing component (0.10): fest seasonality
    timing = CATEGORY_TIMING_PROFILES.get(product_category, 0.60)

    return ScoreBreakdown(
        demand=demand,
        capability=capability,
        economics=economics,
        capacity=capacity,
        timing=timing,
    )


def calculate_rank_score(breakdown: ScoreBreakdown) -> float:
    """Calculate overall weighted rank score:

    score = 0.30 demand + 0.25 capability + 0.20 economics + 0.15 capacity + 0.10 timing
    """
    total = (
        0.30 * breakdown.demand
        + 0.25 * breakdown.capability
        + 0.20 * breakdown.economics
        + 0.15 * breakdown.capacity
        + 0.10 * breakdown.timing
    )
    return round(total, 4)


def validate_evidence_ids(evidence_ids: List[int], db_session: Session) -> None:
    """Verify that all evidence IDs exist in the database (Hard Rule #3).

    Raises:
        InvalidEvidenceError: If any evidence ID does not exist in the demand_signals table.
    """
    if not evidence_ids:
        raise InvalidEvidenceError("Opportunity must contain at least one evidence ID.")

    existing = db_session.query(DemandSignal.id).filter(DemandSignal.id.in_(evidence_ids)).all()
    found_ids = {row[0] for row in existing}

    missing_ids = set(evidence_ids) - found_ids
    if missing_ids:
        raise InvalidEvidenceError(
            f"Opportunity rejected: References nonexistent evidence IDs {sorted(list(missing_ids))}."
        )


def rank_and_validate_opportunities(
    raw_opportunities: List[Any],
    merchant: Any,
    db_session: Session,
) -> List[RankedOpportunity]:
    """Validate evidence IDs against DB and rank opportunities in descending order."""
    merchant_caps = getattr(merchant, "capabilities", []) or []
    merchant_cap_day = getattr(merchant, "capacity_per_day", 50)
    merchant_id = getattr(merchant, "id", 1)

    ranked: List[RankedOpportunity] = []

    for opp in raw_opportunities:
        evidence_ids = getattr(opp, "evidence_signal_ids", [])
        
        # Hard Rule #3 Check: Validate evidence IDs in DB
        validate_evidence_ids(evidence_ids, db_session)

        # Compute pure deterministic scores
        breakdown = compute_component_scores(
            product_category=opp.product_category,
            estimated_units=opp.estimated_units,
            signal_count=getattr(opp, "signal_count", len(evidence_ids)),
            merchant_capabilities=merchant_caps,
            merchant_capacity_per_day=merchant_cap_day,
        )

        rank_score = calculate_rank_score(breakdown)

        # Missing capability lowers confidence
        confidence = opp.confidence_score
        if breakdown.capability < 0.6:
            confidence = max(20, confidence - 20)

        ranked.append(
            RankedOpportunity(
                id=getattr(opp, "id", None),
                merchant_id=merchant_id,
                title=opp.title,
                description=opp.description,
                demand_summary=opp.demand_summary,
                product_category=opp.product_category,
                estimated_units=opp.estimated_units,
                evidence_signal_ids=evidence_ids,
                confidence_score=confidence,
                rank_score=rank_score,
                score_breakdown=breakdown,
                status="IDENTIFIED",
            )
        )

    # Sort descending by rank score
    ranked.sort(key=lambda x: x.rank_score, reverse=True)
    return ranked
