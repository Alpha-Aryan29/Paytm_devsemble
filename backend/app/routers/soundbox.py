from typing import Literal, Optional

from fastapi import APIRouter, Header, Response
from pydantic import BaseModel, Field

from app.auth import resolve_merchant_id
from app.config import settings
from app.security import RateLimiter
from app.services.audio import get_audio_adapter, normalize_for_tts

router = APIRouter(prefix="/api/soundbox", tags=["Soundbox voice"])

_tts_limiter = RateLimiter(settings.RATE_LIMIT_TTS_PER_MIN, 60)


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=400)
    lang: Literal["hi", "en"] = "hi"


@router.post("/speak", responses={200: {"content": {"audio/mpeg": {}, "application/json": {}}}})
def speak(payload: SpeakRequest, x_merchant_id: Optional[int] = Header(None, alias="X-Merchant-Id")):
    """Premium soundbox voice (ElevenLabs) for a signed-in merchant.

    Returns audio/mpeg, or {"fallback": true} so the browser speaks with its own voice.
    Signed-in only (the merchant identity comes from the session token) and rate limited,
    so the ElevenLabs credit cannot be spent by strangers.
    """
    merchant_id = resolve_merchant_id(x_merchant_id)
    if not settings.premium_voice_available:
        return {"fallback": True, "reason": "Premium voice is off."}
    if not _tts_limiter.allow(f"m{merchant_id}"):
        return {"fallback": True, "reason": "Voice rate limit reached; using the browser voice."}
    text = normalize_for_tts(payload.text)
    if not text:
        return {"fallback": True, "reason": "Nothing to say."}
    audio = get_audio_adapter().synthesize(text, payload.lang)
    if not audio:
        return {"fallback": True, "reason": "Voice service unavailable; using the browser voice."}
    return Response(content=audio, media_type="audio/mpeg", headers={"Cache-Control": "private, max-age=86400"})
