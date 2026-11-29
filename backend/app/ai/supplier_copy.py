"""Optional LLM polish for the supplier message.

Hard Rule #2: quantities and dates are computed in engine/production_plan.py. The LLM may only
reword. The polished text is accepted only if every required number/size token survives
verbatim; otherwise the deterministic template is used.
"""

import logging
from typing import Dict, List, Tuple

import httpx

from app.config import settings

logger = logging.getLogger(__name__)
_CACHE: Dict[str, str] = {}


def _ask_gemini(message: str) -> str:
    prompt = (
        "Rewrite this WhatsApp message from an Indian print shop to its blank T-shirt supplier so it reads "
        "naturally and politely in simple Hinglish. Keep EVERY number, size and date exactly as written. "
        "Do not add or change quantities. Max 4 short lines. Return only the message text.\n\n" + message
    )
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent"
        f"?key={settings.GEMINI_API_KEY}"
    )
    with httpx.Client(timeout=8.0) as client:
        resp = client.post(url, json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.3}})
        resp.raise_for_status()
        return resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()


def polish_supplier_message(message: str, required: List[str]) -> Tuple[str, str]:
    """Return (text, source) where source is 'ai' or 'template'."""
    if not settings.ai_available:
        return message, "template"
    if message in _CACHE:
        return _CACHE[message], "ai"
    try:
        text = _ask_gemini(message)
    except Exception as e:  # network, quota, bad response: never block the demo
        logger.warning("Supplier message polish failed (%s); using template", e)
        return message, "template"
    if not text or len(text) > 600 or any(tok not in text for tok in required):
        logger.warning("Polished supplier message dropped a required number; using template")
        return message, "template"
    _CACHE[message] = text
    return text, "ai"
