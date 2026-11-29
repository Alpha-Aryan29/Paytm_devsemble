import base64
import binascii
from typing import List, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.ai.voice import transcribe_voice_note
from app.engine.demand_quality import sender_hash
from app.auth import resolve_merchant_id
from app.config import settings
from app.database import get_db
from app.models.entities import DemandSignal, Merchant, Opportunity as DBOpportunity
from app.ai.discover import discover_opportunities
from app.engine.ranking import rank_and_validate_opportunities, InvalidEvidenceError
from app.schemas.opportunity import (
    GenerateOpportunitiesRequest,
    GenerateOpportunitiesResponse,
    ImportedSignal,
    ImportResult,
    ImportVoiceRequest,
    ImportWhatsAppRequest,
    RankedOpportunity,
)
from app.demo_data import ROOT_DIR
from app.services.whatsapp_import import parse_whatsapp_export
from app.services.opportunity_insights import opportunity_insights, ranking_signal_count

DEMO_CHAT_PATH = ROOT_DIR / "data" / "demo_whatsapp_chat.txt"

router = APIRouter(prefix="/api/opportunities", tags=["Opportunities"])


@router.post("/generate", response_model=GenerateOpportunitiesResponse)
def generate_opportunities(
    payload: GenerateOpportunitiesRequest,
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """Generate, cluster, validate, and rank merchant growth opportunities from customer enquiries.

    Hard Rule #2: Pure Python ranking engine.
    Hard Rule #3: Evidence IDs validated against database.
    Hard Rule #5: Multi-tenant merchant isolation.
    """
    # Verify merchant ownership and existence (Hard Rule #5)
    resolve_merchant_id(x_merchant_id, payload.merchant_id)
    merchant = db.query(Merchant).filter(Merchant.id == payload.merchant_id).first()
    if not merchant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Merchant with ID {payload.merchant_id} not found.",
        )

    # Fetch signals associated with merchant or global synthetic pool
    signals = (
        db.query(DemandSignal)
        .filter(
            (DemandSignal.merchant_id == payload.merchant_id)
            | (DemandSignal.merchant_id.is_(None))
        )
        .all()
    )

    if not signals:
        return GenerateOpportunitiesResponse(
            merchant_id=payload.merchant_id,
            opportunities=[],
            total_signals_evaluated=0,
            signals_clustered=0,
            noise_signals_filtered=0,
        )

    # Step 1: AI extraction, embedding, deduplication, and clustering
    raw_opps, stats = discover_opportunities(signals)
    by_id = {s.id: s for s in signals}
    if settings.FEATURE_SENDER_DEDUP:
        # One customer sending many messages counts once (plus a little for repeats).
        for raw in raw_opps:
            n = ranking_signal_count([by_id[i] for i in raw.evidence_signal_ids if i in by_id])
            if n is not None:
                raw.signal_count = n

    # Step 2: Pure deterministic ranking & DB evidence verification
    try:
        ranked_opps = rank_and_validate_opportunities(raw_opps, merchant, db)
    except InvalidEvidenceError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e),
        )

    # Step 3: Persist or update opportunities in DB
    for opp_data in ranked_opps:
        # Check if opportunity already exists for this merchant and category
        existing_opp = (
            db.query(DBOpportunity)
            .filter(
                DBOpportunity.merchant_id == merchant.id,
                DBOpportunity.product_category == opp_data.product_category,
            )
            .first()
        )

        if existing_opp:
            existing_opp.title = opp_data.title
            existing_opp.description = opp_data.description
            existing_opp.demand_summary = opp_data.demand_summary
            existing_opp.estimated_units = opp_data.estimated_units
            existing_opp.evidence_signal_ids = opp_data.evidence_signal_ids
            existing_opp.confidence_score = opp_data.confidence_score
            db.commit()
            db.refresh(existing_opp)
            opp_data.id = existing_opp.id
        else:
            new_opp = DBOpportunity(
                merchant_id=merchant.id,
                title=opp_data.title,
                description=opp_data.description,
                demand_summary=opp_data.demand_summary,
                product_category=opp_data.product_category,
                estimated_units=opp_data.estimated_units,
                evidence_signal_ids=opp_data.evidence_signal_ids,
                confidence_score=opp_data.confidence_score,
                status="IDENTIFIED",
            )
            db.add(new_opp)
            db.commit()
            db.refresh(new_opp)
            opp_data.id = new_opp.id

    for opp_data in ranked_opps:
        opp_data.insights = opportunity_insights(
            [by_id[i] for i in opp_data.evidence_signal_ids if i in by_id], opp_data.estimated_units, merchant
        )

    return GenerateOpportunitiesResponse(
        merchant_id=merchant.id,
        opportunities=ranked_opps,
        total_signals_evaluated=stats["total"],
        signals_clustered=stats["clustered"],
        noise_signals_filtered=stats["noise"],
    )


@router.get("")
def list_opportunities(
    merchant_id: Optional[int] = None,
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """List all saved opportunities for a merchant."""
    merchant_id = resolve_merchant_id(x_merchant_id, merchant_id)
    opps = (
        db.query(DBOpportunity)
        .filter(DBOpportunity.merchant_id == merchant_id)
        .order_by(DBOpportunity.confidence_score.desc())
        .all()
    )
    merchant = db.query(Merchant).filter(Merchant.id == merchant_id).first()
    ids = {i for o in opps for i in (o.evidence_signal_ids or [])}
    sigs = {
        s.id: s for s in db.query(DemandSignal).filter(
            DemandSignal.id.in_(ids),
            (DemandSignal.merchant_id == merchant_id) | (DemandSignal.merchant_id.is_(None)),
        ).all()
    } if ids else {}
    return [
        {
            "id": o.id,
            "merchant_id": o.merchant_id,
            "title": o.title,
            "description": o.description,
            "demand_summary": o.demand_summary,
            "product_category": o.product_category,
            "estimated_units": o.estimated_units,
            "evidence_signal_ids": o.evidence_signal_ids,
            "confidence_score": o.confidence_score,
            "status": o.status,
            "created_at": o.created_at,
            "insights": opportunity_insights(
                [sigs[i] for i in (o.evidence_signal_ids or []) if i in sigs], o.estimated_units, merchant
            ),
        }
        for o in opps
    ]


@router.get("/signals")
def get_demand_signals(
    ids: Optional[str] = None,
    merchant_id: Optional[int] = None,
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """Retrieve demand signals for the evidence drawer (own + shared synthetic pool only)."""
    merchant_id = resolve_merchant_id(x_merchant_id, merchant_id)
    query = db.query(DemandSignal).filter(
        (DemandSignal.merchant_id == merchant_id) | (DemandSignal.merchant_id.is_(None))
    )
    if ids:
        id_list = [int(i.strip()) for i in ids.split(",") if i.strip().isdigit()]
        query = query.filter(DemandSignal.id.in_(id_list))
    signals = query.all()

    return [
        {
            "id": s.id,
            "source": s.source,
            "raw_text": s.raw_text,
            "category": s.category,
            "detected_quantity": s.detected_quantity,
            "target_date": s.target_date,
            "intent_score": s.intent_score,
            "status": s.status,
            "created_at": s.created_at,
        }
        for s in signals
    ]


# ---------------------------------------------------------------------------
# X-RAY inputs: WhatsApp chat export + voice notes -> demand signals
# ---------------------------------------------------------------------------

def _require_merchant(db: Session, header_id: Optional[int], claimed_id: int) -> Merchant:
    resolve_merchant_id(header_id, claimed_id)
    merchant = db.query(Merchant).filter(Merchant.id == claimed_id).first()
    if not merchant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Merchant not found.")
    return merchant


def _store_signals(db: Session, merchant: Merchant, texts: List[str], source: str,
                   senders: Optional[List[Optional[str]]] = None):
    """Insert each text as a RAW demand signal; skip exact repeats so re-imports are idempotent.

    `senders` (chat imports) are stored only as a per-merchant hash (engine/demand_quality.py).
    """
    existing = {
        t for (t,) in db.query(DemandSignal.raw_text).filter(DemandSignal.merchant_id == merchant.id).all()
    }
    created, skipped, seen = [], 0, set()
    for idx, text in enumerate(texts):
        key = text.strip()
        if not key or key in existing or key in seen:
            skipped += 1
            continue
        seen.add(key)
        sender = senders[idx] if senders else None
        sig = DemandSignal(
            merchant_id=merchant.id, source=source, raw_text=key, status="RAW",
            sender_hash=sender_hash(merchant.id, sender) if sender else None,
        )
        db.add(sig)
        created.append(sig)
    db.commit()
    return [ImportedSignal(id=s.id, source=s.source, raw_text=s.raw_text) for s in created], skipped


@router.post("/import/whatsapp", response_model=ImportResult)
def import_whatsapp_chat(
    payload: ImportWhatsAppRequest,
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """Parse a WhatsApp chat export into demand signals (deterministic parser, no LLM).

    The merchant's own messages are skipped. Senders are stored only as a one-way hash, so the
    same customer is counted once (FEATURE_SENDER_DEDUP); names and numbers are never stored.
    """
    if not settings.FEATURE_WHATSAPP_IMPORT:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="WhatsApp import is switched off.")
    merchant = _require_merchant(db, x_merchant_id, payload.merchant_id)
    if payload.use_demo:
        raw = DEMO_CHAT_PATH.read_text(encoding="utf-8")
    elif payload.text:
        raw = payload.text
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Upload a chat export .txt file.")
    messages = parse_whatsapp_export(raw)
    if not messages:
        raise HTTPException(
            status_code=422,
            detail="No chat messages found. Export the chat from WhatsApp (More > Export chat > Without media) and upload the .txt.",
        )
    own = merchant.name.strip().lower()
    customer_msgs = [m for m in messages if (m.sender or "").strip().lower() != own]
    texts = [m.text for m in customer_msgs]
    senders = [m.sender for m in customer_msgs] if settings.FEATURE_SENDER_DEDUP else None
    created, skipped = _store_signals(db, merchant, texts, "whatsapp", senders)
    return ImportResult(source="whatsapp", messages_found=len(texts), created=created, skipped_duplicates=skipped)


@router.post("/import/voice", response_model=ImportResult)
def import_voice_note(
    payload: ImportVoiceRequest,
    x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id"),
    db: Session = Depends(get_db),
):
    """Transcribe a voice note (Gemini when available, else the demo transcript) into demand signals."""
    if not settings.FEATURE_VOICE:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Voice input is switched off.")
    merchant = _require_merchant(db, x_merchant_id, payload.merchant_id)
    audio = None
    if payload.audio_base64 and not payload.use_demo:
        try:
            audio = base64.b64decode(payload.audio_base64.split(",", 1)[-1], validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Audio is not valid base64.")
    try:
        result = transcribe_voice_note(audio, payload.mime_type, use_demo=payload.use_demo)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=str(e))
    created, skipped = _store_signals(db, merchant, result.requests, "voice")
    return ImportResult(
        source="voice",
        messages_found=len(result.requests),
        created=created,
        skipped_duplicates=skipped,
        transcript=result.transcript,
        engine=result.engine,
        used_fallback=result.used_fallback,
        note=result.note,
    )
