"""Glue between stored demand signals and the pure X-RAY engines (no LLM)."""

from datetime import date, datetime, timedelta, timezone
from typing import Any, List, Optional

from app.ai.extract import fallback_keyword_extractor
from app.config import settings
from app.engine.demand_quality import demand_quality
from app.engine.event_dates import main_event, suggest_cutoff
from app.schemas.opportunity import OpportunityInsights

IST = timezone(timedelta(hours=5, minutes=30))


def today_ist() -> date:
    return datetime.now(IST).date()


def ranking_signal_count(signals: List[Any]) -> Optional[int]:
    """Effective count for ranking, or None to keep discover's own count (no chat senders known)."""
    hashes = [getattr(s, "sender_hash", None) for s in signals]
    if not any(hashes):
        return None
    return demand_quality(hashes).effective_signal_count


def _quantity(signal: Any) -> Optional[int]:
    """Stored quantity, else the deterministic keyword extractor (chat imports store none)."""
    q = getattr(signal, "detected_quantity", None)
    if q:
        return q
    return fallback_keyword_extractor(getattr(signal, "raw_text", "") or "").quantity


def opportunity_insights(signals: List[Any], estimated_units: int, merchant: Any,
                         today: Optional[date] = None) -> Optional[OpportunityInsights]:
    if not (settings.FEATURE_SENDER_DEDUP or settings.FEATURE_EVENT_DATE) or not signals:
        return None
    today = today or today_ist()
    hashes = [getattr(s, "sender_hash", None) if settings.FEATURE_SENDER_DEDUP else None for s in signals]
    q = demand_quality(hashes)
    out = OpportunityInsights(
        total_mentions=q.total_mentions, unique_requesters=q.unique_requesters, repeat_mentions=q.repeat_mentions,
    )
    if settings.FEATURE_EVENT_DATE:
        ev = main_event(
            [((getattr(s, "raw_text", None), getattr(s, "target_date", None)), _quantity(s))
             for s in signals],
            today,
        )
        if ev:
            # Size the batch from the enquiries for this event, never more than the whole cluster.
            units = min(ev.units, estimated_units) if estimated_units else ev.units
            c = suggest_cutoff(ev.event_date, units, getattr(merchant, "capacity_per_day", 50) or 50, today)
            out.event_date, out.event_units, out.other_event_dates = c.event_date, units, list(ev.other_dates)
            out.suggested_cutoff, out.cutoff_feasible, out.cutoff_note = c.cutoff_date, c.feasible, c.note
    return out
