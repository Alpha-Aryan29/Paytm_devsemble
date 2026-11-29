"""Deterministic WhatsApp share messages (English + Hindi). Prices come from integer paise fields."""

import re
from datetime import datetime
from typing import Dict, Optional
from urllib.parse import quote

from app.engine.readiness import format_rupees

_ORIGIN = re.compile(r"^https?://[A-Za-z0-9.\-]+(:\d{1,5})?$")


def valid_origin(origin: str) -> bool:
    return bool(_ORIGIN.match(origin or ""))


def storefront_url(origin: str, slug: str) -> str:
    return f"{origin.rstrip('/')}/c/{slug}"


def share_messages(
    *, title: str, item_name: str, merchant_name: str, price_paise: int, token_paise: int,
    spots_left: int, ends_at: Optional[datetime], url: str,
) -> Dict[str, str]:
    price, token = format_rupees(price_paise), format_rupees(token_paise)
    closes_en = f" · closes {ends_at:%d %b}" if ends_at else ""
    closes_hi = f" · {ends_at:%d %b} तक" if ends_at else ""
    en = (
        f"🎉 {title}\n"
        f"{item_name} for {price}. Reserve your size with a {token} advance token, pay the rest at pickup.\n"
        f"Only {spots_left} spots left{closes_en}.\n"
        f"Reserve here 👉 {url}\n"
        f"— {merchant_name}"
    )
    hi = (
        f"🎉 {title}\n"
        f"{item_name} सिर्फ {price} में। {token} का एडवांस टोकन देकर अपना साइज़ रिज़र्व करें, बाकी पैसे पिकअप पर।\n"
        f"सिर्फ {spots_left} जगह बाकी{closes_hi}।\n"
        f"यहाँ बुक करें 👉 {url}\n"
        f"— {merchant_name}"
    )
    return {"en": en, "hi": hi}


def whatsapp_url(text: str) -> str:
    return f"https://wa.me/?text={quote(text)}"
