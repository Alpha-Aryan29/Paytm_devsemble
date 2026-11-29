import re
import uuid
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth import resolve_merchant_id
from app.database import get_db
from app.models.entities import Campaign, LaunchPlan, Merchant, Opportunity, Reservation
from urllib.parse import quote

from app.ai.copy import generate_campaign_copy
from app.ai.supplier_copy import polish_supplier_message
from app.ai.translate import translate_campaign_copy
from app.config import settings
from app.engine.economics import contribution_report
from app.services.refunds import expire_and_refund, expire_if_due
from app.services.share_kit import share_messages, storefront_url, valid_origin
from app.services.share_kit import whatsapp_url as share_whatsapp_url
from app.engine.production_plan import (
    blanks_needed_by,
    build_supplier_order,
    generate_production_plan,
    paid_units,
    required_tokens,
    supplier_message,
)
from app.engine.readiness import (
    CampaignState,
    evaluate_readiness,
    transition_campaign,
    sync_campaign_state,
    InvalidStateTransitionError,
)
from app.engine.working_capital import DISCLAIMER as LOAN_DISCLAIMER, loan_offer
from app.models.entities import WorkingCapitalFacility
from app.schemas.campaign import (
    AcceptLoanRequest,
    AcceptLoanResponse,
    LoanOfferResponse,
    CampaignResponse,
    CreateCampaignRequest,
    EvaluateExpiryRequest,
    ExpiryResponse,
    LaunchCampaignResponse,
    LaunchPlanResponse,
    ProductionPlanResponse,
    ProductionTaskOut,
    ReadinessResponse,
    ShareKitResponse,
    ShareMessage,
    SupplierOrderOut,
)

router = APIRouter(prefix="/api/campaigns", tags=["Merchant Campaigns"])

# States from which POST /publish is allowed (already-live states are an idempotent no-op).
PUBLISHABLE_STATES = ("DRAFT", "PAUSED", "VALIDATING", "READY", "APPROVED")


def _slugify(text: str) -> str:
    cleaned = re.sub(r"[^\w\s-]", "", text.lower().strip())
    return re.sub(r"[-\s]+", "-", cleaned)


def _verify_merchant_ownership(
    db: Session,
    campaign: Campaign,
    merchant_id: int,
) -> None:
    """Hard Rule #5: Every merchant endpoint must enforce ownership (merchant A cannot access merchant B)."""
    if campaign.merchant_id != merchant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Forbidden: You do not own campaign {campaign.id}.",
        )


def _cutoff_from_opportunity(db: Session, opp: Opportunity, merchant: Merchant) -> Optional[datetime]:
    """FEATURE_EVENT_DATE: booking deadline = the suggested cutoff day, 23:59 IST (engine/event_dates.py)."""
    if not settings.FEATURE_EVENT_DATE or not opp.evidence_signal_ids:
        return None
    from datetime import time
    from app.models.entities import DemandSignal
    from app.services.opportunity_insights import IST, opportunity_insights

    signals = db.query(DemandSignal).filter(
        DemandSignal.id.in_(opp.evidence_signal_ids),
        (DemandSignal.merchant_id == merchant.id) | (DemandSignal.merchant_id.is_(None)),
    ).all()
    ins = opportunity_insights(signals, opp.estimated_units, merchant)
    if not ins or not ins.suggested_cutoff or not ins.cutoff_feasible:
        return None
    return datetime.combine(ins.suggested_cutoff, time(23, 59), tzinfo=IST).astimezone(timezone.utc)


@router.post("", response_model=CampaignResponse, status_code=status.HTTP_201_CREATED)
def create_campaign_draft(
    payload: CreateCampaignRequest,
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """Create a versioned draft campaign from an opportunity with AI copy generation.

    Hard Rule #1: All money stored/computed as integer paise.
    Hard Rule #5: Merchant ownership strictly enforced.
    """
    resolve_merchant_id(x_merchant_id, payload.merchant_id)

    merchant = db.query(Merchant).filter(Merchant.id == payload.merchant_id).first()
    if not merchant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Merchant with ID {payload.merchant_id} not found.",
        )

    # Opportunity validation
    opp_demand_summary = None
    opp_category = "t_shirt"
    ends_at = payload.ends_at
    if payload.opportunity_id:
        opp = db.query(Opportunity).filter(Opportunity.id == payload.opportunity_id).first()
        if not opp:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Opportunity {payload.opportunity_id} not found.",
            )
        # Merchant ownership check on opportunity
        if opp.merchant_id != merchant.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Forbidden: Opportunity does not belong to this merchant.",
            )
        opp_demand_summary = opp.demand_summary
        opp_category = opp.product_category
        if ends_at is None:
            ends_at = _cutoff_from_opportunity(db, opp, merchant)

    # AI copy and SKU generation if not provided
    sku = payload.sku
    desc = payload.description
    marketing = payload.marketing_copy
    terms = payload.terms

    if not all([sku, desc, marketing, terms]):
        ai_copy = generate_campaign_copy(
            title=payload.title,
            product_category=opp_category,
            item_name=payload.item_name,
            demand_summary=opp_demand_summary,
        )
        sku = sku or ai_copy.sku
        desc = desc or ai_copy.description
        marketing = marketing or ai_copy.marketing_copy
        terms = terms or ai_copy.terms

    # Base price defaults to 1.4x target price if not specified
    base_price = payload.base_price_paise or int(payload.target_price_paise * 1.35)

    # Generate unique slug
    base_slug = _slugify(payload.title)
    unique_slug = f"{base_slug}-{uuid.uuid4().hex[:6]}"

    campaign = Campaign(
        merchant_id=merchant.id,
        opportunity_id=payload.opportunity_id,
        title=payload.title,
        slug=unique_slug,
        item_name=payload.item_name,
        sku=sku,
        description=desc,
        marketing_copy=marketing,
        terms=terms,
        version=1,
        state=CampaignState.DRAFT.value,
        base_price_paise=base_price,
        target_price_paise=payload.target_price_paise,
        cost_price_paise=payload.cost_price_paise,
        fixed_cost_paise=payload.fixed_cost_paise or 0,
        voucher_deposit_paise=payload.voucher_deposit_paise,
        voucher_discount_paise=payload.voucher_discount_paise or 0,
        min_units=payload.min_units or 18,
        max_units=payload.max_units or 50,
        reserved_units=0,
        production_days=payload.production_days or 1,
        costs_verified=bool(payload.costs_verified),
        starts_at=payload.starts_at,
        ends_at=ends_at,
    )

    db.add(campaign)
    db.commit()
    db.refresh(campaign)
    return campaign


@router.get("", response_model=list[CampaignResponse])
def list_campaigns(
    merchant_id: Optional[int] = Query(None),
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """List all campaigns belonging to the merchant."""
    eff_merchant_id = resolve_merchant_id(x_merchant_id, merchant_id)
    # Oldest first, so the app's default selection (first campaign) is stable.
    return db.query(Campaign).filter(Campaign.merchant_id == eff_merchant_id).order_by(Campaign.id).all()


@router.get("/{campaign_id}", response_model=CampaignResponse)
def get_campaign(
    campaign_id: int,
    merchant_id: Optional[int] = Query(None),
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """Get single campaign by ID with ownership check."""
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found.")
    eff_merchant_id = resolve_merchant_id(x_merchant_id, merchant_id)
    _verify_merchant_ownership(db, campaign, eff_merchant_id)
    return campaign


@router.patch("/{campaign_id}", response_model=CampaignResponse)
def update_campaign_parameters(
    campaign_id: int,
    payload: dict,
    merchant_id: Optional[int] = Query(None),
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """Edit parameters of a campaign:

    Bumps version, invalidates approval, and regresses APPROVED/READY states to VALIDATING.
    """
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found.")
    eff_merchant_id = resolve_merchant_id(x_merchant_id, merchant_id)
    _verify_merchant_ownership(db, campaign, eff_merchant_id)

    from app.engine.readiness import edit_campaign_parameters

    edit_campaign_parameters(
        campaign,
        target_price_paise=payload.get("target_price_paise"),
        cost_price_paise=payload.get("cost_price_paise"),
        fixed_cost_paise=payload.get("fixed_cost_paise"),
        production_days=payload.get("production_days"),
        max_units=payload.get("max_units"),
        costs_verified=payload.get("costs_verified"),
    )

    db.commit()
    db.refresh(campaign)
    return campaign


@router.get("/{campaign_id}/reservations")
def list_campaign_reservations(
    campaign_id: int,
    merchant_id: Optional[int] = Query(None),
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """List all reservations for a campaign."""
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found.")
    eff_merchant_id = resolve_merchant_id(x_merchant_id, merchant_id)
    _verify_merchant_ownership(db, campaign, eff_merchant_id)

    reservations = (
        db.query(Reservation)
        .filter(Reservation.campaign_id == campaign.id)
        .order_by(Reservation.created_at.desc())
        .all()
    )

    return [
        {
            "id": r.id,
            "customer_name": r.customer_name,
            "customer_phone": r.customer_phone,
            "customer_email": r.customer_email,
            "units_reserved": r.units_reserved,
            "deposit_paid_paise": r.deposit_paid_paise,
            "idempotency_key": r.idempotency_key,
            "voucher_code": r.voucher_code,
            "status": r.status,
            "sizes": r.sizes,
            "line_items": r.line_items,
            "paid_at": r.paid_at,
            "consent_at": r.consent_at,
            "created_at": r.created_at,
        }
        for r in reservations
    ]


@router.get("/{campaign_id}/readiness", response_model=ReadinessResponse)
def get_campaign_readiness(
    campaign_id: int,
    merchant_id: Optional[int] = Query(None),
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """Evaluate all 5 readiness gates and re-sync campaign state.

    Hard Rule #2: Deterministic engine evaluation in engine/readiness.py.
    Hard Rule #5: Merchant ownership enforced.
    """
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found.")

    eff_merchant_id = resolve_merchant_id(x_merchant_id, merchant_id)
    _verify_merchant_ownership(db, campaign, eff_merchant_id)

    # Deadline passed with the gate failing -> refund tokens now (idempotent; flag-gated).
    expire_if_due(db, campaign)

    merchant = db.query(Merchant).filter(Merchant.id == campaign.merchant_id).first()
    reservations = db.query(Reservation).filter(Reservation.campaign_id == campaign.id).all()

    # Pure deterministic readiness evaluation
    report = evaluate_readiness(campaign, reservations, merchant)

    # Sync state if regression is detected
    old_state = campaign.state
    new_state = sync_campaign_state(campaign, reservations, merchant)
    if new_state.value != old_state:
        db.commit()
        db.refresh(campaign)

    return ReadinessResponse(
        campaign_id=campaign.id,
        state=campaign.state,
        version=campaign.version,
        is_ready=report.is_ready,
        readiness_score=report.readiness_score,
        break_even_units=report.break_even_units,
        buffered_target_units=report.buffered_target_units,
        confirmed_units=report.confirmed_units,
        capacity_units=report.capacity_units,
        required_cash_paise=report.required_cash_paise,
        merchant_budget_paise=report.merchant_budget_paise,
        unit_contribution_paise=report.unit_contribution_paise,
        projected_margin_paise=report.projected_margin_paise,
        pending_units=report.pending_units,
        credit_paise=report.credit_paise,
        loan_offer=(
            _loan_offer_response(campaign, report)
            if settings.FEATURE_WORKING_CAPITAL and not report.gates["cash"].passed
            else None
        ),
        gates={
            name: {
                "passed": g.passed,
                "reason": g.reason,
                "details": g.details,
                "fix": g.fix,
            }
            for name, g in report.gates.items()
        },
    )


@router.post("/{campaign_id}/publish", response_model=CampaignResponse)
def publish_campaign(
    campaign_id: int,
    merchant_id: Optional[int] = Query(None),
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """Publish a campaign to the public storefront so it can collect paid reservations.

    Publishing is demand *validation*: it makes the storefront live (DRAFT/PAUSED -> VALIDATING)
    without requiring demand yet. If every launch gate already passes, it moves on to READY.
    The launch gate itself is still enforced separately by POST /launch.

    Hard Rule #2: gate logic stays in engine/readiness.py.
    Hard Rule #5: Merchant ownership enforced.
    """
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found.")

    eff_merchant_id = resolve_merchant_id(x_merchant_id, merchant_id)
    _verify_merchant_ownership(db, campaign, eff_merchant_id)

    merchant = db.query(Merchant).filter(Merchant.id == campaign.merchant_id).first()
    reservations = db.query(Reservation).filter(Reservation.campaign_id == campaign.id).all()

    if campaign.state not in PUBLISHABLE_STATES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Campaign in state {campaign.state} cannot be published.",
        )

    # Never put a loss-making offer in front of customers.
    report = evaluate_readiness(campaign, reservations, merchant)
    if not report.gates["positive_margin"].passed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot publish: price must be higher than variable cost.",
        )

    # Translate the approved copy to Hindi once, at publish. Never blocks publishing.
    if settings.FEATURE_HINDI and not campaign.copy_hi:
        try:
            _store_hindi_copy(campaign, merchant)
        except Exception:  # pragma: no cover - translation must never stop a publish
            pass

    try:
        if campaign.state in (CampaignState.DRAFT.value, CampaignState.PAUSED.value):
            transition_campaign(campaign, CampaignState.VALIDATING, reservations, merchant)
        if campaign.state == CampaignState.VALIDATING.value and report.is_ready:
            transition_campaign(campaign, CampaignState.READY, reservations, merchant)
        db.commit()
        db.refresh(campaign)
    except InvalidStateTransitionError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    return campaign


@router.post("/{campaign_id}/launch", response_model=LaunchCampaignResponse)
def launch_campaign(
    campaign_id: int,
    merchant_id: Optional[int] = Query(None),
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """Transactional launch: re-checks all gates server-side, locks approved_version,

    creates LaunchPlan with cost & capacity snapshot, and sets state to APPROVED.
    Hard Rule #2: Pure Python server-side verification.
    Hard Rule #5: Merchant ownership enforced.
    """
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found.")

    eff_merchant_id = resolve_merchant_id(x_merchant_id, merchant_id)
    _verify_merchant_ownership(db, campaign, eff_merchant_id)

    merchant = db.query(Merchant).filter(Merchant.id == campaign.merchant_id).first()
    reservations = db.query(Reservation).filter(Reservation.campaign_id == campaign.id).all()

    # Re-check all gates server-side (Hard Rule #2)
    report = evaluate_readiness(campaign, reservations, merchant)
    if not report.is_ready:
        failed_gates = [g.name for g in report.gates.values() if not g.passed]
        reasons = [f"{g.name}: {g.reason}" for g in report.gates.values() if not g.passed]
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot launch campaign. Failing gates: {failed_gates}. Details: {reasons}",
        )

    # Begin transaction
    try:
        # Walk the legal path to READY: DRAFT -> VALIDATING -> READY.
        # (VALIDATING -> VALIDATING is illegal, which broke launching a published campaign.)
        if campaign.state == CampaignState.DRAFT.value:
            transition_campaign(campaign, CampaignState.VALIDATING, reservations, merchant)
        if campaign.state == CampaignState.VALIDATING.value:
            transition_campaign(campaign, CampaignState.READY, reservations, merchant)

        # Transition to APPROVED (locks campaign.approved_version)
        transition_campaign(campaign, CampaignState.APPROVED, reservations, merchant)

        # Create or update LaunchPlan with snapshot
        launch_plan = db.query(LaunchPlan).filter(LaunchPlan.campaign_id == campaign.id).first()
        now = datetime.now(timezone.utc)

        if not launch_plan:
            launch_plan = LaunchPlan(
                campaign_id=campaign.id,
                merchant_id=campaign.merchant_id,
                readiness_score=report.readiness_score,
                break_even_units=report.break_even_units,
                projected_margin_paise=report.projected_margin_paise,
                max_loss_paise=campaign.fixed_cost_paise,
                unit_cost_paise_snapshot=campaign.cost_price_paise,
                capacity_snapshot=merchant.capacity_per_day,  # per-day capacity (production plan batches by day)
                is_approved=True,
                approved_at=now,
                channel_plan={"storefront": True, "whatsapp_broadcast": True},
                contingency_notes="All 5 readiness gates cleared. Capacity and margin locked.",
            )
            db.add(launch_plan)
        else:
            launch_plan.readiness_score = report.readiness_score
            launch_plan.break_even_units = report.break_even_units
            launch_plan.projected_margin_paise = report.projected_margin_paise
            launch_plan.max_loss_paise = campaign.fixed_cost_paise
            launch_plan.unit_cost_paise_snapshot = campaign.cost_price_paise
            launch_plan.capacity_snapshot = merchant.capacity_per_day
            launch_plan.is_approved = True
            launch_plan.approved_at = now

        db.commit()
        db.refresh(campaign)
        db.refresh(launch_plan)

        return LaunchCampaignResponse(
            campaign=CampaignResponse.model_validate(campaign),
            launch_plan=LaunchPlanResponse.model_validate(launch_plan),
            message="Campaign successfully launched! LaunchPlan snapshot created and version locked.",
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Launch failed during transaction: {str(e)}",
        )


@router.post("/{campaign_id}/reservations/{reservation_id}/cancel")
def cancel_reservation(
    campaign_id: int,
    reservation_id: int,
    merchant_id: Optional[int] = Query(None),
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """Cancel a reservation and recompute readiness (may regress campaign state).

    Hard Rule #5: Merchant ownership enforced.
    """
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found.")

    eff_merchant_id = resolve_merchant_id(x_merchant_id, merchant_id)
    _verify_merchant_ownership(db, campaign, eff_merchant_id)

    reservation = (
        db.query(Reservation)
        .filter(Reservation.id == reservation_id, Reservation.campaign_id == campaign.id)
        .first()
    )
    if not reservation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reservation not found.")

    if reservation.status == "CANCELLED":
        return {
            "message": "Reservation was already cancelled.",
            "campaign_state": campaign.state,
            "reserved_units": campaign.reserved_units,
        }

    # Cancel reservation and restore spots
    reservation.status = "CANCELLED"
    campaign.reserved_units = max(0, campaign.reserved_units - reservation.units_reserved)

    # Recompute readiness and check state regression
    merchant = db.query(Merchant).filter(Merchant.id == campaign.merchant_id).first()
    active_reservations = (
        db.query(Reservation)
        .filter(Reservation.campaign_id == campaign.id, Reservation.status != "CANCELLED")
        .all()
    )

    new_state = sync_campaign_state(campaign, active_reservations, merchant)

    db.commit()
    db.refresh(campaign)

    return {
        "message": "Reservation cancelled successfully.",
        "reservation_id": reservation.id,
        "campaign_id": campaign.id,
        "campaign_state": campaign.state,
        "reserved_units": campaign.reserved_units,
        "spots_left": campaign.max_units - campaign.reserved_units,
    }


@router.get("/{campaign_id}/production-plan", response_model=ProductionPlanResponse)
def get_production_plan(
    campaign_id: int,
    merchant_id: Optional[int] = Query(None),
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """After launch: production schedule, supplier blank-stock order and contribution report.

    Everything is computed from PAID reservations in engine/ (Hard Rule #2).
    """
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found.")
    _verify_merchant_ownership(db, campaign, resolve_merchant_id(x_merchant_id, merchant_id))

    launch_plan = db.query(LaunchPlan).filter(LaunchPlan.campaign_id == campaign.id).first()
    if campaign.state not in ("APPROVED", "IN_PRODUCTION", "FULFILLED") or not launch_plan or not launch_plan.is_approved:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Launch the campaign first to get the production plan.")

    merchant = db.query(Merchant).filter(Merchant.id == campaign.merchant_id).first()
    reservations = db.query(Reservation).filter(Reservation.campaign_id == campaign.id).all()
    units = paid_units(reservations)
    if units <= 0:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="No paid reservations yet.")

    start = (launch_plan.approved_at or datetime.now(timezone.utc)).date()
    plan = generate_production_plan(campaign, launch_plan, merchant, start_date=start, total_units=units)

    supplier = None
    if settings.FEATURE_SUPPLIER_MESSAGE:
        order = build_supplier_order(reservations, campaign.item_name, blanks_needed_by(plan))
        template = supplier_message(order, merchant.name)
        text, source = polish_supplier_message(template, required_tokens(order))
        supplier = SupplierOrderOut(
            item_name=order.item_name,
            total_units=order.total_units,
            sizes=order.sizes,
            unsized_units=order.unsized_units,
            needed_by=order.needed_by.isoformat(),
            message=text,
            message_source=source,
            whatsapp_url=f"https://wa.me/?text={quote(text)}",
        )

    tokens = sum(r.deposit_paid_paise for r in reservations if r.status in ("CONFIRMED", "REDEEMED"))
    report = contribution_report(
        units, campaign.target_price_paise, campaign.cost_price_paise, campaign.fixed_cost_paise, tokens
    )
    return ProductionPlanResponse(
        campaign_id=campaign.id,
        state=campaign.state,
        paid_units=units,
        capacity_per_day=plan.capacity_per_day,
        total_batches=plan.total_batches,
        start_date=plan.start_date.isoformat(),
        end_date=plan.end_date.isoformat(),
        tasks=[
            ProductionTaskOut(
                task_type=t.task_type, label=t.label, start_date=t.start_date.isoformat(),
                end_date=t.end_date.isoformat(), units=t.units, batch_number=t.batch_number, details=t.details,
            )
            for t in plan.tasks
        ],
        total_material_cost_paise=plan.total_material_cost_paise,
        supplier=supplier,
        report=report,
    )


@router.get("/{campaign_id}/share-kit", response_model=ShareKitResponse)
def get_share_kit(
    campaign_id: int,
    origin: str = Query(..., description="Public base URL of the storefront, e.g. http://192.168.1.5:5173"),
    merchant_id: Optional[int] = Query(None),
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """WhatsApp share kit for a live campaign: EN + HI messages with the storefront link and deadline."""
    if not settings.FEATURE_SHARE_KIT:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Share kit is switched off.")
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found.")
    _verify_merchant_ownership(db, campaign, resolve_merchant_id(x_merchant_id, merchant_id))
    if campaign.state not in ("VALIDATING", "READY", "APPROVED"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Publish the storefront first.")
    if not valid_origin(origin):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="origin must look like http(s)://host[:port]")

    merchant = db.query(Merchant).filter(Merchant.id == campaign.merchant_id).first()
    url = storefront_url(origin, campaign.slug)
    spots_left = max(0, campaign.max_units - campaign.reserved_units)
    texts = share_messages(
        title=campaign.title, item_name=campaign.item_name, merchant_name=merchant.name,
        price_paise=campaign.target_price_paise, token_paise=campaign.voucher_deposit_paise,
        spots_left=spots_left, ends_at=campaign.ends_at, url=url,
    )
    return ShareKitResponse(
        campaign_id=campaign.id,
        storefront_url=url,
        messages=[ShareMessage(lang=k, text=v, whatsapp_url=share_whatsapp_url(v)) for k, v in texts.items()],
        title=campaign.title,
        item_name=campaign.item_name,
        merchant_name=merchant.name,
        price_paise=campaign.target_price_paise,
        token_paise=campaign.voucher_deposit_paise,
        spots_left=spots_left,
        ends_at=campaign.ends_at,
    )


def _store_hindi_copy(campaign: Campaign, merchant: Merchant) -> None:
    source = {
        "title": campaign.title,
        "item_name": campaign.item_name,
        "description": campaign.description,
        "marketing_copy": campaign.marketing_copy,
        "terms": campaign.terms,
    }
    copy_hi, origin = translate_campaign_copy(
        source, campaign.target_price_paise, campaign.voucher_deposit_paise, merchant.name
    )
    campaign.copy_hi = copy_hi
    campaign.copy_hi_source = origin


@router.post("/{campaign_id}/translate", response_model=CampaignResponse)
def translate_campaign(
    campaign_id: int,
    merchant_id: Optional[int] = Query(None),
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """(Re)generate and store the Hindi storefront copy. Gemini if available, else templates."""
    if not settings.FEATURE_HINDI:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Hindi storefront is switched off.")
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found.")
    _verify_merchant_ownership(db, campaign, resolve_merchant_id(x_merchant_id, merchant_id))
    merchant = db.query(Merchant).filter(Merchant.id == campaign.merchant_id).first()
    _store_hindi_copy(campaign, merchant)
    db.commit()
    db.refresh(campaign)
    return campaign


@router.post("/{campaign_id}/evaluate-expiry", response_model=ExpiryResponse)
def evaluate_expiry(
    campaign_id: int,
    payload: EvaluateExpiryRequest,
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """Check the booking deadline; if it passed and the gate failed, refund every paid token.

    Decision in engine/expiry.py; refunds go through the MOCK adapter, one per reservation
    (event_id "refund:<id>"), so calling this twice never refunds twice.
    `simulate_deadline` (demo button) is accepted only with ENV=MOCK.
    """
    if not settings.FEATURE_AUTO_REFUND:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Auto-refund is switched off.")
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found.")
    _verify_merchant_ownership(db, campaign, resolve_merchant_id(x_merchant_id, payload.merchant_id))
    if payload.simulate_deadline and settings.ENV.upper() != "MOCK":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Simulating the deadline is a demo-only (ENV=MOCK) tool.")

    out = expire_and_refund(db, campaign, simulate_deadline=payload.simulate_deadline)
    return ExpiryResponse(campaign_id=campaign.id, **out.__dict__)



# --- Working capital (demo; engine/working_capital.py) ---------------------------------------

def _loan_offer_response(campaign: Campaign, report) -> LoanOfferResponse:
    offer = loan_offer(
        demand_passed=report.gates["demand"].passed,
        margin_passed=report.gates["positive_margin"].passed,
        required_cash_paise=report.required_cash_paise,
        available_cash_paise=report.merchant_budget_paise + report.credit_paise,
        paid_units=report.confirmed_units,
        price_paise=campaign.target_price_paise,
    )
    return LoanOfferResponse(
        campaign_id=campaign.id, credit_paise=report.credit_paise, disclaimer=LOAN_DISCLAIMER, **offer.__dict__
    )


def _owned_campaign_report(db: Session, campaign_id: int, merchant_id: int):
    if not settings.FEATURE_WORKING_CAPITAL:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Working capital is switched off.")
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campaign not found.")
    _verify_merchant_ownership(db, campaign, merchant_id)
    merchant = db.query(Merchant).filter(Merchant.id == campaign.merchant_id).first()
    reservations = db.query(Reservation).filter(Reservation.campaign_id == campaign.id).all()
    return campaign, evaluate_readiness(campaign, reservations, merchant)


@router.get("/{campaign_id}/loan-offer", response_model=LoanOfferResponse)
def get_loan_offer(
    campaign_id: int,
    merchant_id: Optional[int] = Query(None),
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """Demo working-capital offer for the cash gate. Never calls a real lending API."""
    campaign, report = _owned_campaign_report(db, campaign_id, resolve_merchant_id(x_merchant_id, merchant_id))
    return _loan_offer_response(campaign, report)


@router.post("/{campaign_id}/loan-offer/accept", response_model=AcceptLoanResponse)
def accept_loan_offer(
    campaign_id: int,
    payload: AcceptLoanRequest,
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """Accept the current demo offer. Atomic (conditional UPDATE) and idempotent.

    The amount must equal the current offer, so a stale screen cannot accept a different amount.
    """
    from sqlalchemy import update
    from sqlalchemy.exc import IntegrityError

    campaign, report = _owned_campaign_report(db, campaign_id, resolve_merchant_id(x_merchant_id, payload.merchant_id))
    offer = _loan_offer_response(campaign, report)
    if offer.shortfall_paise == 0:
        existing = (
            db.query(WorkingCapitalFacility)
            .filter(WorkingCapitalFacility.campaign_id == campaign.id)
            .order_by(WorkingCapitalFacility.id.desc())
            .first()
        )
        if existing:
            return AcceptLoanResponse(
                campaign_id=campaign.id, action="ALREADY_ACCEPTED", credit_paise=report.credit_paise,
                facility_id=existing.id, disclaimer=LOAN_DISCLAIMER,
            )
    if not offer.eligible:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=offer.reason)
    if payload.amount_paise != offer.amount_paise:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The offer has changed since it was shown. Refresh and review the new amount.",
        )

    seen = campaign.approved_credit_paise or 0
    try:
        bumped = db.execute(
            update(Campaign)
            .where(Campaign.id == campaign.id, Campaign.approved_credit_paise == seen)
            .values(approved_credit_paise=seen + offer.amount_paise)
            .execution_options(synchronize_session=False)
        )
        if bumped.rowcount != 1:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Another request changed the credit. Refresh.")
        facility = WorkingCapitalFacility(
            facility_key=f"wc:{campaign.id}:{seen}",
            campaign_id=campaign.id,
            merchant_id=campaign.merchant_id,
            amount_paise=offer.amount_paise,
            pipeline_paise=offer.pipeline_paise,
            status="ACCEPTED",
        )
        db.add(facility)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This offer was already accepted.")
    db.refresh(campaign)
    return AcceptLoanResponse(
        campaign_id=campaign.id, action="ACCEPTED", credit_paise=campaign.approved_credit_paise,
        facility_id=facility.id, disclaimer=LOAN_DISCLAIMER,
    )
