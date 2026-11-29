"""Hindi storefront copy: translated once, stored, numbers never altered."""

import app.ai.translate as translate
from app.ai.translate import HindiCopy, fallback_hindi, numbers_preserved, translate_campaign_copy
from app.config import settings
from app.demo_data import DEMO_COPY_HI
from tests.conftest import M1, make_campaign

SRC = {
    "title": "Fest Tee 2026",
    "item_name": "Black Tee",
    "description": "180 GSM cotton",
    "marketing_copy": "Only ₹499. Reserve with ₹50.",
    "terms": "1. Pay ₹50 now.\n2. Sizes S-XXL.",
}


def test_fallback_uses_numeric_fields():
    hi = fallback_hindi(SRC, 49_900, 5_000, "Sharma Print Studio")
    assert "₹499" in hi.marketing_copy and "₹50" in hi.marketing_copy
    assert "₹50" in hi.terms and "Sharma Print Studio" in hi.terms
    assert hi.title == "Fest Tee 2026"


def test_numbers_check_rejects_changed_price():
    good = HindiCopy(title="फेस्ट टी 2026", item_name="ब्लैक टी", description="180 GSM कॉटन",
                     marketing_copy="सिर्फ ₹499। ₹50 से रिज़र्व करें।", terms="1. अभी ₹50 दें।\n2. साइज़ S-XXL।")
    assert numbers_preserved(SRC, good)
    bad = good.model_copy(update={"marketing_copy": "सिर्फ ₹399। ₹50 से रिज़र्व करें।"})
    assert not numbers_preserved(SRC, bad)


def test_ai_translation_with_changed_number_falls_back(monkeypatch):
    monkeypatch.setattr(settings, "AI_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "k")
    monkeypatch.setattr(translate, "_gemini_translate", lambda s: HindiCopy(
        title="फेस्ट टी 2026", item_name="टी", description="180", marketing_copy="₹399", terms="₹50"))
    _, source = translate_campaign_copy(SRC, 49_900, 5_000, "Shop")
    assert source == "template"


def test_ai_translation_accepted_when_numbers_kept(monkeypatch):
    monkeypatch.setattr(settings, "AI_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "k")
    good = HindiCopy(title="फेस्ट टी 2026", item_name="ब्लैक टी", description="180 GSM कॉटन",
                     marketing_copy="सिर्फ ₹499। ₹50 से।", terms="1. ₹50 अभी।\n2. S-XXL")
    monkeypatch.setattr(translate, "_gemini_translate", lambda s: good)
    copy, source = translate_campaign_copy(SRC, 49_900, 5_000, "Shop")
    assert source == "ai" and copy["marketing_copy"] == "सिर्फ ₹499। ₹50 से।"


def test_publish_stores_hindi_copy_once(client, db_session):
    c = make_campaign(db_session, state="DRAFT", slug="hi-draft", marketing_copy="Only ₹499", terms="Pay ₹50")
    client.post(f"/api/campaigns/{c.id}/publish", headers=M1)
    db_session.refresh(c)
    assert c.copy_hi_source == "template" and "₹499" in c.copy_hi["marketing_copy"]
    first = dict(c.copy_hi)
    client.post(f"/api/campaigns/{c.id}/publish", headers=M1)          # idempotent: not re-translated
    db_session.refresh(c)
    assert c.copy_hi == first
    public = client.get("/public/campaigns/hi-draft").json()
    assert public["copy_hi"]["marketing_copy"] == first["marketing_copy"]


def test_translate_endpoint_and_flag(client, db_session, monkeypatch):
    c = make_campaign(db_session, slug="hi-live")
    assert client.post(f"/api/campaigns/{c.id}/translate", headers=M1).json()["copy_hi"]["title"] == "College Fest T-Shirts"
    assert client.post(f"/api/campaigns/{c.id}/translate", headers={"X-Merchant-Id": "2"}).status_code == 403
    monkeypatch.setattr(settings, "FEATURE_HINDI", False)
    assert client.get("/public/campaigns/hi-live").json()["copy_hi"] is None


def test_demo_hindi_copy_keeps_reference_numbers():
    assert "₹499" in DEMO_COPY_HI["marketing_copy"] and "₹50" in DEMO_COPY_HI["terms"]
    assert DEMO_COPY_HI["terms"].count("\n") == 3
