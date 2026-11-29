"""One-time Hindi translation of approved campaign copy, stored on the campaign.

Hard Rule #2: the LLM only writes text. Prices shown on the storefront are rendered from integer
paise fields, never from this copy. A translation is accepted only if every number in each source
field survives verbatim; otherwise (or offline) deterministic template strings are used.
"""

import json
import logging
import re
from typing import Dict, Optional, Tuple

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.config import settings
from app.engine.readiness import format_rupees

logger = logging.getLogger(__name__)

FIELDS = ("title", "item_name", "description", "marketing_copy", "terms")


class HindiCopy(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    item_name: str = Field(min_length=1, max_length=300)
    description: Optional[str] = Field(default=None, max_length=3000)
    marketing_copy: Optional[str] = Field(default=None, max_length=3000)
    terms: Optional[str] = Field(default=None, max_length=5000)


def _numbers(text: Optional[str]) -> list:
    return re.findall(r"\d[\d,]*", text or "")


def numbers_preserved(source: Dict[str, Optional[str]], translated: HindiCopy) -> bool:
    for f in FIELDS:
        out = getattr(translated, f) or ""
        if any(n not in out for n in _numbers(source.get(f))):
            return False
    return True


def fallback_hindi(source: Dict[str, Optional[str]], price_paise: int, token_paise: int, merchant_name: str) -> HindiCopy:
    """Deterministic Hindi copy built from numeric fields (no translation of numbers)."""
    price, token = format_rupees(price_paise), format_rupees(token_paise)
    return HindiCopy(
        title=source["title"] or "",
        item_name=source["item_name"] or "",
        description=source.get("description"),  # product specs stay as written
        marketing_copy=(
            f"{source['title']} सिर्फ {price} में। {token} का एडवांस टोकन देकर अपना साइज़ अभी रिज़र्व करें। "
            f"काफ़ी ऑर्डर कन्फर्म होने पर ही छपाई शुरू होगी।"
        ),
        terms=(
            f"1. साइज़ रिज़र्व करने के लिए अभी {token} का एडवांस टोकन दें। बाकी पैसे पिकअप पर।\n"
            f"2. बैच कन्फर्म होने पर ही छपाई शुरू होगी। अगर बैच नहीं बना, तो पूरा टोकन वापस।\n"
            f"3. साइज़: S, M, L, XL, XXL।\n"
            f"4. {merchant_name} के काउंटर पर अपना रिज़र्वेशन कोड दिखाएँ।"
        ),
    )


def _gemini_translate(source: Dict[str, Optional[str]]) -> HindiCopy:
    prompt = (
        "Translate this shop campaign copy into simple, natural Hindi (Devanagari) for college students in India. "
        "Keep brand names, sizes (S, M, L, XL, XXL) and EVERY number and ₹ amount exactly as written. "
        "Return ONLY JSON with the same keys.\n\n" + json.dumps(source, ensure_ascii=False)
    )
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent"
        f"?key={settings.GEMINI_API_KEY}"
    )
    with httpx.Client(timeout=12.0) as client:
        resp = client.post(url, json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2},
        })
        resp.raise_for_status()
        text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
    return HindiCopy(**json.loads(text))


def translate_campaign_copy(
    source: Dict[str, Optional[str]], price_paise: int, token_paise: int, merchant_name: str
) -> Tuple[dict, str]:
    """Return (hindi_copy_dict, source) where source is 'ai' or 'template'."""
    if settings.ai_available:
        try:
            out = _gemini_translate(source)
            if numbers_preserved(source, out):
                return out.model_dump(), "ai"
            logger.warning("Hindi translation changed a number; using template")
        except (httpx.HTTPError, KeyError, IndexError, ValueError, json.JSONDecodeError, ValidationError) as e:
            logger.warning("Hindi translation failed (%s); using template", e)
    return fallback_hindi(source, price_paise, token_paise, merchant_name).model_dump(), "template"
