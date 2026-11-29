"""X-RAY inputs: WhatsApp chat export + voice notes become demand signals with real evidence."""

import base64
from pathlib import Path

import pytest

import app.ai.voice as voice
from app.ai.voice import DEMO_TRANSCRIPT, VoiceTranscription, split_requests, transcribe_voice_note
from app.config import settings
from app.models.entities import DemandSignal
from app.services.whatsapp_import import parse_whatsapp_export
from tests.conftest import M1, M2

DEMO_CHAT = (Path(__file__).resolve().parents[2] / "data" / "demo_whatsapp_chat.txt").read_text(encoding="utf-8")


# --- parser ---------------------------------------------------------------

def test_android_export_parses_messages_and_skips_noise():
    msgs = parse_whatsapp_export(DEMO_CHAT)
    texts = [m.text for m in msgs]
    assert not any("end-to-end encrypted" in t for t in texts)
    assert not any("Media omitted" in t or "message was deleted" in t for t in texts)
    assert "Do you print hoodies? Need 20 for our dance crew before 15 Dec, navy blue" in texts  # multi-line joined
    assert all(m.sender for m in msgs)


def test_ios_export_format():
    raw = (
        "[24/11/26, 10:14:03 AM] Neha: Need 30 black tshirts\n"
        "‎[24/11/26, 10:15:10 AM] Neha: ‎image omitted\n"
        "[24/11/26, 10:16:00 PM] Kunal: 20 hoodies chahiye\nfor dance crew\n"
    )
    msgs = parse_whatsapp_export(raw)
    assert [(m.sender, m.text) for m in msgs] == [
        ("Neha", "Need 30 black tshirts"),
        ("Kunal", "20 hoodies chahiye for dance crew"),
    ]


def test_parser_ignores_non_chat_text():
    assert parse_whatsapp_export("hello\nthis is not an export") == []


# --- WhatsApp endpoint ------------------------------------------------------

def _wa(client, text=DEMO_CHAT, headers=M1, merchant_id=1):
    return client.post("/api/opportunities/import/whatsapp", headers=headers,
                       json={"merchant_id": merchant_id, "filename": "chat.txt", "text": text})


def test_whatsapp_import_creates_signals_without_merchant_messages(client, db_session):
    db_session.query(DemandSignal).delete()
    db_session.commit()
    body = _wa(client).json()
    texts = [s["raw_text"] for s in body["created"]]
    assert body["source"] == "whatsapp"
    assert all(s["source"] == "whatsapp" for s in body["created"])
    assert not any("Shop open hai" in t or "Ok noted" in t for t in texts)  # merchant's own lines skipped
    assert any("30 black t-shirts" in t for t in texts)
    rows = db_session.query(DemandSignal).filter_by(source="whatsapp").all()
    assert {r.id for r in rows} == {s["id"] for s in body["created"]}
    assert all(r.merchant_id == 1 for r in rows)


def test_whatsapp_reimport_is_idempotent(client, db_session):
    first = _wa(client).json()
    second = _wa(client).json()
    assert len(first["created"]) > 0
    assert second["created"] == []
    assert second["skipped_duplicates"] == len(first["created"])


def test_whatsapp_import_rejects_non_export_and_other_merchant(client):
    assert _wa(client, text="just some notes").status_code == 422
    assert _wa(client, headers=M2).status_code == 403
    assert _wa(client, merchant_id=99, headers={"X-Merchant-Id": "99"}).status_code == 404


def test_whatsapp_demo_chat_option(client):
    body = client.post("/api/opportunities/import/whatsapp", headers=M1, json={"merchant_id": 1, "use_demo": True}).json()
    assert len(body["created"]) >= 5
    assert client.post("/api/opportunities/import/whatsapp", headers=M1, json={"merchant_id": 1}).status_code == 400


def test_whatsapp_import_flag(client, monkeypatch):
    monkeypatch.setattr(settings, "FEATURE_WHATSAPP_IMPORT", False)
    assert _wa(client).status_code == 400


# --- voice --------------------------------------------------------------------

def test_demo_transcript_splits_into_product_requests():
    reqs = split_requests(DEMO_TRANSCRIPT)
    assert len(reqs) == 3
    assert "40 black t-shirts" in reqs[0]
    assert "25 hoodies" in reqs[1]
    assert reqs[2].startswith("photography club") and "15 mugs" in reqs[2]


def test_voice_without_ai_uses_demo_transcript_and_says_so():
    r = transcribe_voice_note(b"fake-audio", "audio/webm")
    assert r.used_fallback and r.engine == "demo_transcript"
    assert "no API key" in r.note


def test_voice_uses_validated_gemini_output(monkeypatch):
    monkeypatch.setattr(settings, "AI_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(voice, "_gemini_transcribe", lambda a, m: VoiceTranscription(
        transcript="Bhaiya 60 tshirts chahiye fest ke liye", requests=["60 tshirts chahiye fest ke liye", "", "x"]))
    r = transcribe_voice_note(b"audio", "audio/webm")
    assert r.engine == "gemini" and not r.used_fallback
    assert r.requests == ["60 tshirts chahiye fest ke liye"]  # empty / too-short items dropped by the schema


def test_voice_falls_back_when_gemini_fails(monkeypatch):
    monkeypatch.setattr(settings, "AI_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")

    def boom(a, m):
        raise ValueError("bad json")

    monkeypatch.setattr(voice, "_gemini_transcribe", boom)
    r = transcribe_voice_note(b"audio", "audio/webm")
    assert r.used_fallback and r.transcript == DEMO_TRANSCRIPT


def test_voice_too_large():
    with pytest.raises(ValueError):
        transcribe_voice_note(b"x" * (voice.MAX_AUDIO_BYTES + 1), "audio/webm")


def _voice(client, **body):
    return client.post("/api/opportunities/import/voice", headers=M1, json={"merchant_id": 1, **body})


def test_voice_endpoint_demo_creates_signals(client, db_session):
    body = _voice(client, use_demo=True).json()
    assert body["used_fallback"] and body["engine"] == "demo_transcript"
    assert len(body["created"]) == 3
    assert all(s["source"] == "voice" for s in body["created"])


def test_voice_endpoint_bad_base64(client):
    assert _voice(client, audio_base64="%%%not-base64%%%").status_code == 400


def test_voice_endpoint_recording_without_ai_falls_back(client):
    audio = base64.b64encode(b"\x1aE\xdf\xa3fake-webm").decode()
    body = _voice(client, audio_base64=f"data:audio/webm;base64,{audio}").json()
    assert body["used_fallback"] and "no API key" in body["note"]


# --- end to end: new evidence reaches opportunities ---------------------------------

def test_imported_signals_become_opportunity_evidence(client, db_session):
    voice_ids = {s["id"] for s in _voice(client, use_demo=True).json()["created"]}
    wa_ids = {s["id"] for s in _wa(client).json()["created"]}
    opps = client.post("/api/opportunities/generate", headers=M1, json={"merchant_id": 1}).json()["opportunities"]
    by_cat = {o["product_category"]: set(o["evidence_signal_ids"]) for o in opps}
    assert by_cat["t_shirt"] & voice_ids and by_cat["t_shirt"] & wa_ids
    assert by_cat["hoodie"] & voice_ids          # "cultural committee ... 25 hoodies" (was misread as tee)
    assert by_cat["mug"] & voice_ids
    all_ids = {s.id for s in db_session.query(DemandSignal).all()}
    assert all(ids <= all_ids for ids in by_cat.values())  # evidence IDs exist (Hard Rule #3)
