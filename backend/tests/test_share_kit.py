"""WhatsApp share kit: deterministic EN/HI messages with link, price, token and deadline."""

from datetime import datetime, timezone
from urllib.parse import unquote

from app.config import settings
from tests.conftest import M1, M2, make_campaign

ORIGIN = "http://192.168.1.5:5173"


def _kit(client, cid, origin=ORIGIN, headers=M1):
    return client.get(f"/api/campaigns/{cid}/share-kit", params={"origin": origin}, headers=headers)


def test_share_kit_messages(client, db_session):
    c = make_campaign(db_session, reserved_units=58, max_units=80,
                      ends_at=datetime(2026, 12, 4, 18, 0, tzinfo=timezone.utc))
    body = _kit(client, c.id).json()
    assert body["storefront_url"] == "http://192.168.1.5:5173/c/fest-tees"
    msgs = {m["lang"]: m for m in body["messages"]}
    en, hi = msgs["en"]["text"], msgs["hi"]["text"]
    for text in (en, hi):
        assert "₹499" in text and "₹50" in text and "22" in text and "04 Dec" in text
        assert body["storefront_url"] in text
    assert "advance token" in en and "एडवांस टोकन" in hi
    assert unquote(msgs["hi"]["whatsapp_url"].split("text=", 1)[1]) == hi
    assert "cost" not in str(body) and "22000" not in str(body)   # no costs leak into share copy


def test_share_kit_rules(client, db_session, monkeypatch):
    draft = make_campaign(db_session, slug="draft", state="DRAFT")
    live = make_campaign(db_session, slug="live")
    assert _kit(client, draft.id).status_code == 409
    assert _kit(client, live.id, origin="javascript:alert(1)").status_code == 400
    assert _kit(client, live.id, origin="http://evil.com/phish?x=").status_code == 400
    assert _kit(client, live.id, headers=M2).status_code == 403
    monkeypatch.setattr(settings, "FEATURE_SHARE_KIT", False)
    assert _kit(client, live.id).status_code == 400
