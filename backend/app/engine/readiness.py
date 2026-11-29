"""MITRA Deterministic Readiness Gate Evaluation & State Machine.

Hard Rule #1: All money stored and computed strictly as integer paise.
Hard Rule #2: Pure Python deterministic engine; LLM NEVER computes readiness or approves launch.
Hard Rule #8: Covered by comprehensive pytest tests.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional
from app.engine.economics import (
    contribution_per_unit,
    break_even_units,
    buffered_target,
)


class CampaignState(str, Enum):
    DRAFT = "DRAFT"
    VALIDATING = "VALIDATING"
    READY = "READY"
    APPROVED = "APPROVED"
    IN_PRODUCTION = "IN_PRODUCTION"
    FULFILLED = "FULFILLED"
    PAUSED = "PAUSED"
    CANCELLED = "CANCELLED"
    EXPIRED_REFUNDED = "EXPIRED_REFUNDED"  # deadline passed with the gate failing; tokens refunded


class InvalidStateTransitionError(Exception):
    """Raised when an illegal state machine transition is attempted."""
    pass


class ReadinessGateError(Exception):
    """Raised when readiness verification fails for an operation requiring it."""
    pass


@dataclass
class GateResult:
    name: str
    passed: bool
    reason: str
    details: Dict[str, Any] = field(default_factory=dict)
    fix: Optional[str] = None  # Deterministic, human-readable suggestion when the gate fails


def format_rupees(paise: int) -> str:
    """Integer paise -> '₹1,234' (or '₹1,234.50'). Display only; never used for math."""
    sign = "-" if paise < 0 else ""
    rupees, rem = divmod(abs(int(paise)), 100)
    return f"{sign}₹{rupees:,}" + (f".{rem:02d}" if rem else "")


@dataclass
class ReadinessReport:
    is_ready: bool
    readiness_score: int  # 0 to 100
    gates: Dict[str, GateResult]
    break_even_units: int
    buffered_target_units: int
    confirmed_units: int
    capacity_units: int
    required_cash_paise: int
    merchant_budget_paise: int
    unit_contribution_paise: int
    projected_margin_paise: int
    pending_units: int = 0  # reserved but advance token not yet paid; never counted as demand
    credit_paise: int = 0  # accepted demo working capital, counted as available cash


def _get_val(obj: Any, key: str, default: Any = None) -> Any:
    """Helper to access attributes from SQLAlchemy models, Pydantic objects, or dicts."""
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def evaluate_readiness(
    campaign: Any,
    reservations: List[Any],
    merchant: Any,
) -> ReadinessReport:
    """Evaluate all 5 readiness gates for a campaign:

    1. positive_margin: Price > variable cost.
    2. demand: Confirmed reservation units >= buffered target.
    3. cash: Total costs (fixed + variable of target units) <= merchant budget.
    4. costs_verified: Merchant has formally verified cost inputs.
    5. capacity: Confirmed reservation units <= merchant capacity within deadline.

    Returns:
        ReadinessReport with individual gate pass/fail, reasons, and overall score (0-100).
    """
    price_paise = _get_val(campaign, "target_price_paise")
    cost_paise = _get_val(campaign, "cost_price_paise")
    fixed_cost_paise = _get_val(campaign, "fixed_cost_paise", 0) or 0
    costs_verified = bool(_get_val(campaign, "costs_verified", False))
    production_days = _get_val(campaign, "production_days", 1) or 1
    
    merchant_budget = _get_val(merchant, "budget_paise", 0)
    credit_paise = int(_get_val(campaign, "approved_credit_paise", 0) or 0)
    available_cash = merchant_budget + credit_paise
    merchant_capacity_per_day = _get_val(merchant, "capacity_per_day", 0)
    total_capacity = merchant_capacity_per_day * production_days

    # Calculate confirmed reservation units
    # Only PAID reservations (CONFIRMED/REDEEMED) count as demand; unpaid holds are reported separately.
    confirmed_units = 0
    pending_units = 0
    for r in reservations:
        status = _get_val(r, "status", "CONFIRMED")
        if status in ("CONFIRMED", "REDEEMED"):
            confirmed_units += _get_val(r, "units_reserved", 1)
        elif status == "PENDING_PAYMENT":
            pending_units += _get_val(r, "units_reserved", 1)

    gates: Dict[str, GateResult] = {}

    # 1. Gate: Positive Margin
    has_positive_margin = False
    unit_contrib = 0
    if price_paise is not None and cost_paise is not None:
        try:
            unit_contrib = contribution_per_unit(price_paise, cost_paise)
            has_positive_margin = unit_contrib > 0
        except ValueError:
            has_positive_margin = False

    if has_positive_margin:
        gates["positive_margin"] = GateResult(
            name="positive_margin",
            passed=True,
            reason=f"Positive unit contribution: {unit_contrib} paise (₹{unit_contrib / 100:.2f})",
            details={"contribution_paise": unit_contrib},
        )
    else:
        gates["positive_margin"] = GateResult(
            name="positive_margin",
            passed=False,
            reason=f"Unit price ({price_paise} paise) must be greater than variable cost ({cost_paise} paise)",
            details={"contribution_paise": unit_contrib},
        )

    # 2. Gate: Demand (confirmed units >= buffered target)
    if has_positive_margin and unit_contrib > 0:
        be_units = break_even_units(fixed_cost_paise, unit_contrib)
        target_units = buffered_target(be_units, 0.20)
        # Ensure at least minimum viable unit target
        if target_units == 0:
            target_units = _get_val(campaign, "min_units", 1) or 1
    else:
        be_units = 0
        target_units = _get_val(campaign, "min_units", 1) or 1

    demand_passed = confirmed_units >= target_units
    if demand_passed:
        demand_reason = f"Confirmed units ({confirmed_units}) >= buffered target ({target_units})"
    else:
        demand_reason = f"Confirmed units ({confirmed_units}) < buffered target ({target_units})"

    gates["demand"] = GateResult(
        name="demand",
        passed=demand_passed,
        reason=demand_reason,
        details={
            "confirmed_units": confirmed_units,
            "break_even_units": be_units,
            "buffered_target_units": target_units,
        },
    )

    # 3. Gate: Cash (fixed + variable cost of target units <= merchant budget)
    # Target units cash requirement is checked
    eval_units = max(target_units, confirmed_units)
    required_cash_paise = fixed_cost_paise + (eval_units * cost_paise if cost_paise else 0)
    cash_passed = required_cash_paise <= available_cash

    if credit_paise:
        cash_reason = (
            f"Required cash {format_rupees(required_cash_paise)} "
            f"{'<=' if cash_passed else 'exceeds'} budget {format_rupees(merchant_budget)} "
            f"+ working capital {format_rupees(credit_paise)} = {format_rupees(available_cash)}"
        )
    elif cash_passed:
        cash_reason = (
            f"Required cash {required_cash_paise} paise (₹{required_cash_paise // 100:,}) "
            f"<= budget {merchant_budget} paise (₹{merchant_budget // 100:,})"
        )
    else:
        cash_reason = (
            f"Required cash {required_cash_paise} paise (₹{required_cash_paise // 100:,}) "
            f"exceeds merchant budget {merchant_budget} paise (₹{merchant_budget // 100:,})"
        )

    gates["cash"] = GateResult(
        name="cash",
        passed=cash_passed,
        reason=cash_reason,
        details={
            "required_cash_paise": required_cash_paise,
            "merchant_budget_paise": merchant_budget,
            "credit_paise": credit_paise,
            "available_cash_paise": available_cash,
        },
    )

    # 4. Gate: Costs Verified
    gates["costs_verified"] = GateResult(
        name="costs_verified",
        passed=costs_verified,
        reason="Costs verified by merchant" if costs_verified else "Cost and pricing inputs have not been verified",
        details={"costs_verified": costs_verified},
    )

    # 5. Gate: Capacity (confirmed units <= capacity within deadline)
    capacity_passed = confirmed_units <= total_capacity
    if capacity_passed:
        cap_reason = (
            f"Confirmed demand ({confirmed_units} units) within capacity "
            f"({total_capacity} units across {production_days} day(s))"
        )
    else:
        cap_reason = (
            f"Confirmed demand ({confirmed_units} units) exceeds merchant capacity "
            f"({total_capacity} units across {production_days} day(s))"
        )

    gates["capacity"] = GateResult(
        name="capacity",
        passed=capacity_passed,
        reason=cap_reason,
        details={
            "confirmed_units": confirmed_units,
            "total_capacity": total_capacity,
            "capacity_per_day": merchant_capacity_per_day,
            "production_days": production_days,
        },
    )

    _attach_fixes(
        gates,
        price_paise=price_paise,
        cost_paise=cost_paise,
        fixed_cost_paise=fixed_cost_paise,
        confirmed_units=confirmed_units,
        target_units=target_units,
        required_cash_paise=required_cash_paise,
        merchant_budget=available_cash,
        capacity_per_day=merchant_capacity_per_day,
        production_days=production_days,
        total_capacity=total_capacity,
    )

    # Summary
    is_ready = all(g.passed for g in gates.values())
    passed_count = sum(1 for g in gates.values() if g.passed)
    readiness_score = passed_count * 20  # 5 gates * 20 points = 100

    projected_margin = (confirmed_units * unit_contrib) - fixed_cost_paise if has_positive_margin else -fixed_cost_paise

    return ReadinessReport(
        is_ready=is_ready,
        readiness_score=readiness_score,
        gates=gates,
        break_even_units=be_units,
        buffered_target_units=target_units,
        confirmed_units=confirmed_units,
        capacity_units=total_capacity,
        required_cash_paise=required_cash_paise,
        merchant_budget_paise=merchant_budget,
        unit_contribution_paise=unit_contrib,
        projected_margin_paise=projected_margin,
        pending_units=pending_units,
        credit_paise=credit_paise,
    )


def _attach_fixes(
    gates: Dict[str, GateResult],
    *,
    price_paise: Optional[int],
    cost_paise: Optional[int],
    fixed_cost_paise: int,
    confirmed_units: int,
    target_units: int,
    required_cash_paise: int,
    merchant_budget: int,
    capacity_per_day: int,
    production_days: int,
    total_capacity: int,
) -> None:
    """Add a concrete, deterministic fix suggestion (and suggested values) to each failed gate."""
    g = gates["positive_margin"]
    if not g.passed and price_paise is not None and cost_paise is not None:
        g.fix = (
            f"Price {format_rupees(price_paise)} does not cover the variable cost "
            f"{format_rupees(cost_paise)}. Raise the price above {format_rupees(cost_paise)} "
            f"or find a cheaper supplier."
        )

    g = gates["demand"]
    if not g.passed:
        missing = target_units - confirmed_units
        g.details["missing_units"] = missing
        g.fix = (
            f"{confirmed_units} paid of {target_units} needed (break-even + 20% buffer). "
            f"Get {missing} more reservation(s): share the storefront link on WhatsApp, "
            f"or lower fixed costs to reduce the break-even."
        )

    g = gates["cash"]
    if not g.passed:
        shortfall = required_cash_paise - merchant_budget
        g.details["shortfall_paise"] = shortfall
        fix = f"Needs {format_rupees(required_cash_paise)} but budget is {format_rupees(merchant_budget)} (short by {format_rupees(shortfall)})."
        if cost_paise and merchant_budget > fixed_cost_paise:
            affordable = (merchant_budget - fixed_cost_paise) // cost_paise
            g.details["suggested_max_units"] = affordable
            fix += f" Cap reservations at {affordable} units or collect a larger advance token."
        else:
            fix += " Lower the fixed cost or collect a larger advance token."
        g.fix = fix

    g = gates["costs_verified"]
    if not g.passed:
        g.fix = "Check the price, variable cost and fixed cost in Studio, then tick 'Costs verified'."

    g = gates["capacity"]
    if not g.passed and capacity_per_day > 0:
        overflow = confirmed_units - total_capacity
        extra_days = (overflow + capacity_per_day - 1) // capacity_per_day  # ceil, integers only
        g.details["suggested_production_days"] = production_days + extra_days
        g.details["suggested_max_units"] = total_capacity
        g.details["overflow_units"] = overflow
        g.fix = (
            f"{confirmed_units} reserved but capacity is {total_capacity} by the deadline. "
            f"Extend the deadline by {extra_days} day(s), or cap reservations at {total_capacity} "
            f"and refund the extra {overflow}."
        )


# ---------------------------------------------------------------------------
# State Machine Transitions & Approval Invalidation
# ---------------------------------------------------------------------------

VALID_TRANSITIONS: Dict[CampaignState, List[CampaignState]] = {
    CampaignState.DRAFT: [CampaignState.VALIDATING, CampaignState.CANCELLED],
    CampaignState.VALIDATING: [CampaignState.READY, CampaignState.DRAFT, CampaignState.PAUSED, CampaignState.CANCELLED, CampaignState.EXPIRED_REFUNDED],
    CampaignState.READY: [CampaignState.APPROVED, CampaignState.VALIDATING, CampaignState.PAUSED, CampaignState.CANCELLED, CampaignState.EXPIRED_REFUNDED],
    CampaignState.APPROVED: [CampaignState.IN_PRODUCTION, CampaignState.VALIDATING, CampaignState.PAUSED, CampaignState.CANCELLED],
    CampaignState.IN_PRODUCTION: [CampaignState.FULFILLED, CampaignState.PAUSED, CampaignState.CANCELLED],
    CampaignState.FULFILLED: [],  # Terminal
    CampaignState.PAUSED: [CampaignState.VALIDATING, CampaignState.READY, CampaignState.APPROVED, CampaignState.IN_PRODUCTION, CampaignState.CANCELLED, CampaignState.EXPIRED_REFUNDED],
    CampaignState.CANCELLED: [],  # Terminal
    CampaignState.EXPIRED_REFUNDED: [],  # Terminal (engine/expiry.py)
}


def transition_campaign(
    campaign: Any,
    target_state: CampaignState,
    reservations: List[Any],
    merchant: Any,
) -> CampaignState:
    """Transition campaign to target_state with gate validation.

    Raises:
        InvalidStateTransitionError: If the transition is illegal or gates fail.
    """
    current_state = CampaignState(_get_val(campaign, "state", CampaignState.DRAFT))

    if target_state not in VALID_TRANSITIONS.get(current_state, []):
        raise InvalidStateTransitionError(
            f"Illegal state transition from {current_state.value} to {target_state.value}."
        )

    # Gate verification when moving to READY
    if target_state == CampaignState.READY:
        report = evaluate_readiness(campaign, reservations, merchant)
        if not report.is_ready:
            failed_gates = [g.name for g in report.gates.values() if not g.passed]
            raise InvalidStateTransitionError(
                f"Cannot transition to READY: readiness gates failed: {failed_gates}"
            )

    # Gate verification and version binding when moving to APPROVED
    elif target_state == CampaignState.APPROVED:
        report = evaluate_readiness(campaign, reservations, merchant)
        if not report.is_ready:
            failed_gates = [g.name for g in report.gates.values() if not g.passed]
            raise InvalidStateTransitionError(
                f"Cannot approve campaign: readiness gates failed: {failed_gates}"
            )
        # Bind approval to exact campaign version
        version = _get_val(campaign, "version", 1)
        if hasattr(campaign, "approved_version"):
            campaign.approved_version = version
        elif isinstance(campaign, dict):
            campaign["approved_version"] = version

    # Production transition requires valid approval
    elif target_state == CampaignState.IN_PRODUCTION:
        version = _get_val(campaign, "version", 1)
        approved_version = _get_val(campaign, "approved_version")
        if approved_version != version:
            raise InvalidStateTransitionError(
                f"Cannot begin production: approved version ({approved_version}) does not match current version ({version})."
            )

    # Apply state
    if hasattr(campaign, "state"):
        campaign.state = target_state.value if isinstance(campaign.state, str) else target_state
    elif isinstance(campaign, dict):
        campaign["state"] = target_state.value

    return target_state


def sync_campaign_state(
    campaign: Any,
    reservations: List[Any],
    merchant: Any,
) -> CampaignState:
    """Check if campaign should regress due to failing gates or invalidated approval.

    If in READY or APPROVED:
    - If gates fail -> regresses to VALIDATING.
    - If APPROVED and version was bumped without re-approval -> regresses to VALIDATING.
    """
    current_state = CampaignState(_get_val(campaign, "state", CampaignState.DRAFT))

    if current_state in (CampaignState.READY, CampaignState.APPROVED):
        # 1. Check version invalidation for APPROVED state
        if current_state == CampaignState.APPROVED:
            version = _get_val(campaign, "version", 1)
            approved_version = _get_val(campaign, "approved_version")
            if approved_version != version:
                # Regress state to VALIDATING
                _set_state(campaign, CampaignState.VALIDATING)
                _set_approved_version(campaign, None)
                return CampaignState.VALIDATING

        # 2. Check readiness gates
        report = evaluate_readiness(campaign, reservations, merchant)
        if not report.is_ready:
            # Gate failure regresses state to VALIDATING
            _set_state(campaign, CampaignState.VALIDATING)
            _set_approved_version(campaign, None)
            return CampaignState.VALIDATING

    return current_state


def edit_campaign_parameters(
    campaign: Any,
    *,
    target_price_paise: Optional[int] = None,
    cost_price_paise: Optional[int] = None,
    fixed_cost_paise: Optional[int] = None,
    production_days: Optional[int] = None,
    max_units: Optional[int] = None,
    costs_verified: Optional[bool] = None,
) -> int:
    """Edit parameters of a campaign:

    - Bumps version (campaign.version += 1) if financial/capacity params changed.
    - Invalidates approval (approved_version = None).
    - If in APPROVED or READY, regresses state to VALIDATING.
    Returns:
        new version number.
    """
    changed = False

    if target_price_paise is not None:
        _set_val(campaign, "target_price_paise", target_price_paise)
        changed = True

    if cost_price_paise is not None:
        _set_val(campaign, "cost_price_paise", cost_price_paise)
        changed = True

    if fixed_cost_paise is not None:
        _set_val(campaign, "fixed_cost_paise", fixed_cost_paise)
        changed = True

    if production_days is not None:
        _set_val(campaign, "production_days", production_days)
        changed = True

    if max_units is not None:
        _set_val(campaign, "max_units", max_units)
        changed = True

    if costs_verified is not None:
        _set_val(campaign, "costs_verified", costs_verified)
        changed = True

    if changed:
        current_version = _get_val(campaign, "version", 1)
        new_version = current_version + 1
        _set_val(campaign, "version", new_version)

        # Invalidate approval
        _set_approved_version(campaign, None)

        # Regress state if needed
        state = CampaignState(_get_val(campaign, "state", CampaignState.DRAFT))
        if state in (CampaignState.READY, CampaignState.APPROVED):
            _set_state(campaign, CampaignState.VALIDATING)

        return new_version

    return _get_val(campaign, "version", 1)


def _set_val(obj: Any, key: str, val: Any) -> None:
    if isinstance(obj, dict):
        obj[key] = val
    else:
        setattr(obj, key, val)


def _set_state(campaign: Any, state: CampaignState) -> None:
    if hasattr(campaign, "state"):
        campaign.state = state.value if isinstance(campaign.state, str) else state
    elif isinstance(campaign, dict):
        campaign["state"] = state.value


def _set_approved_version(campaign: Any, ver: Optional[int]) -> None:
    if hasattr(campaign, "approved_version"):
        campaign.approved_version = ver
    elif isinstance(campaign, dict):
        campaign["approved_version"] = ver
