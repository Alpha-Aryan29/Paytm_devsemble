"""X-RAY extras: distinct customers (hashed senders) and event-date booking cutoff."""

from datetime import date, datetime, timezone

import pytest

from app.config import settings
from app.engine.demand_quality import demand_quality, normalize_sender, sender_hash
from app.engine.event_dates import main_event, parse_event_dates, suggest_cutoff
from app.models.entities import Campaign, DemandSignal, Opportunity
from app.services import opportunity_insights as oi
from tests.conftest import M1

TODAY = date(2026, 11, 29)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(oi, "today_ist", lambda: TODAY)


# --- demand quality --------------------------------------------------------

def test_sender_normalisation_and_hash_privacy():
    assert normalize_sender("+91 98765 43210") == normalize_sender("098765-43210") == "9876543210"
    assert normalize_sender("  Rohit   CR ") == "rohit cr"
    h = sender_hash(1, "Rohit CR")
    assert h == sender_hash(1, "rohit cr") and len(h) == 64 and "rohit" not in h
    assert sender_hash(2, "Rohit CR") != h  # per-merchant: hashes cannot be joined across shops
    assert sender_hash(1, "  ") is None


def test_one_loud_customer_counts_once():
    q = demand_quality(["a"] * 6 + ["b", None, None])
    assert (q.total_mentions, q.unique_requesters, q.repeat_mentions) == (9, 4, 5)
    assert q.effective_signal_count == 4 + 5 // 5
    assert demand_quality([None, None]).unique_requesters == 2  # CSV / voice: each its own requester


# --- event dates -----------------------------------------------------------

@pytest.mark.parametrize("text,expected", [
    ("Fest week Dec 15", date(2026, 12, 15)),
    ("names on back by 12th Dec.", date(2026, 12, 12)),
    ("Need 20 for our dance crew\nbefore 15 Dec, navy blue", date(2026, 12, 15)),
    ("deliver on 15/12 please", date(2026, 12, 15)),
    ("event on 3rd of January", date(2027, 1, 3)),
    ("need them by 20 Nov", date(2027, 11, 20)),  # already past -> next year
    ("next friday", date(2026, 12, 4)),            # 29 Nov 2026 is a Sunday
])
def test_parses_explicit_dates(text, expected):
    assert parse_event_dates(text, TODAY)[0] == expected


@pytest.mark.parametrize("text", [
    "Sizes kal bhejta hu", "5.5 inch logo", "ready in 1-2 days", "31/02", "80 black tshirts", "Diwali ke liye", "",
])
def test_ignores_loose_or_invalid_dates(text):
    assert parse_event_dates(text, TODAY) == []


def test_main_event_is_the_date_with_most_units_and_cutoff_math():
    ev = main_event([
        (("80 tshirts", "Fest week Dec 15"), 80),
        (("45 tees by 12th Dec.", None), 45),
        (("25 tees", "Next Friday"), 25),
        (("no date here", None), 300),
    ], TODAY)
    assert (ev.event_date, ev.units) == (date(2026, 12, 15), 80)
    assert ev.other_dates == (date(2026, 12, 4), date(2026, 12, 12))
    tie = main_event([(("by 15 Dec",), 10), (("by 12 Dec",), 10)], TODAY)
    assert tie.event_date == date(2026, 12, 12)
    assert main_event([(("no date",), 5)], TODAY) is None
    c = suggest_cutoff(date(2026, 12, 15), target_units=80, capacity_per_day=50, today=TODAY)
    assert (c.production_days, c.procurement_days, c.cutoff_date, c.feasible) == (2, 2, date(2026, 12, 11), True)
    assert "11 Dec" in c.note
    tight = suggest_cutoff(date(2026, 12, 1), target_units=80, capacity_per_day=50, today=TODAY)
    assert not tight.feasible and "Too tight" in tight.note


# --- API -------------------------------------------------------------------

CHAT = """24/11/26, 10:14 am - Rohit CR: Fest ke liye 45 black tshirts chahiye
24/11/26, 10:15 am - Rohit CR: logo front pe, naam back pe
24/11/26, 10:16 am - Rohit CR: before 15 Dec chahiye
24/11/26, 11:00 am - Sharma Print Studio: Ok noted
24/11/26, 11:43 am - Kunal: Need 20 tshirts for dance crew
"""


def test_whatsapp_import_stores_only_hashes(client, db_session):
    r = client.post("/api/opportunities/import/whatsapp", headers=M1,
                    json={"merchant_id": 1, "filename": "chat.txt", "text": CHAT})
    assert r.status_code == 200, r.text
    rows = db_session.query(DemandSignal).filter(DemandSignal.source == "whatsapp", DemandSignal.id > 2).all()
    assert len(rows) == 4
    hashes = [s.sender_hash for s in rows]
    assert len(set(hashes)) == 2 and all(len(h) == 64 for h in hashes)
    assert not any("Rohit" in (s.raw_text + (s.sender_hash or "")) for s in rows)


def test_sender_dedup_flag_off_stores_no_hash(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "FEATURE_SENDER_DEDUP", False)
    client.post("/api/opportunities/import/whatsapp", headers=M1,
                json={"merchant_id": 1, "filename": "chat.txt", "text": CHAT})
    assert all(s.sender_hash is None for s in db_session.query(DemandSignal).filter(DemandSignal.id > 2))


def _opp_with_signals(db):
    h = sender_hash(1, "Rohit CR")
    sigs = [
        DemandSignal(id=10, merchant_id=1, source="whatsapp", raw_text="45 tshirts", category="t_shirt", sender_hash=h),
        DemandSignal(id=11, merchant_id=1, source="whatsapp", raw_text="45 tshirts before 15 Dec", category="t_shirt",
                     sender_hash=h, detected_quantity=45),
        DemandSignal(id=12, merchant_id=1, source="csv", raw_text="80 tees", category="t_shirt", target_date="12th Dec",
                     detected_quantity=80),
    ]
    db.add_all(sigs)
    opp = Opportunity(merchant_id=1, title="Fest tees", product_category="t_shirt", estimated_units=80,
                      evidence_signal_ids=[10, 11, 12], confidence_score=80)
    db.add(opp)
    db.commit()
    return opp


def test_opportunity_list_shows_customers_and_cutoff(client, db_session):
    _opp_with_signals(db_session)
    [o] = client.get("/api/opportunities", headers=M1).json()
    ins = o["insights"]
    assert (ins["total_mentions"], ins["unique_requesters"], ins["repeat_mentions"]) == (3, 2, 1)
    # 80 units for 12 Dec beats 45 for 15 Dec; 80 units / 50 per day = 2 days + 2 stock days
    assert ins["event_date"] == "2026-12-12" and ins["event_units"] == 80
    assert ins["suggested_cutoff"] == "2026-12-08" and ins["other_event_dates"] == ["2026-12-15"]
    assert ins["cutoff_feasible"] is True


def test_draft_from_opportunity_prefills_deadline(client, db_session, monkeypatch):
    opp = _opp_with_signals(db_session)
    body = dict(merchant_id=1, opportunity_id=opp.id, title="Fest Tees", item_name="Tee",
                target_price_paise=49_900, cost_price_paise=22_000)
    c = client.post("/api/campaigns", json=body, headers=M1).json()
    # 8 Dec 23:59 IST == 8 Dec 18:29 UTC
    assert c["ends_at"].startswith("2026-12-08T18:29")

    explicit = client.post("/api/campaigns", json={**body, "title": "Fest Tees 2", "ends_at": "2026-12-05T10:00:00Z"},
                           headers=M1).json()
    assert explicit["ends_at"].startswith("2026-12-05T10:00")

    monkeypatch.setattr(settings, "FEATURE_EVENT_DATE", False)
    off = client.post("/api/campaigns", json={**body, "title": "Fest Tees 3"}, headers=M1).json()
    assert off["ends_at"] is None
