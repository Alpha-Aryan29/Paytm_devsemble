"""Voice-note input for X-RAY.

Hard Rule #2: the LLM only transcribes and splits text into requests.
Hard Rule #3: its output is validated with Pydantic before use.
Fallback: with no API key / no internet / any failure, a stored demo transcript is used,
so the demo always works offline. The UI is told which path was taken.
"""

import base64
import json
import logging
import re
from dataclasses import dataclass, field
from typing import List, Optional

import httpx
from pydantic import BaseModel, Field, ValidationError, field_validator

from app.config import settings

logger = logging.getLogger(__name__)

MAX_AUDIO_BYTES = 8 * 1024 * 1024

# Pre-recorded demo voice note (Hinglish), transcribed. Used whenever live transcription isn't available.
DEMO_TRANSCRIPT = (
    "Namaste Sharma ji, main Ankit bol raha hu, NSS coordinator. "
    "Humein fest ke liye 40 black t-shirts chahiye, front pe fest ka logo. "
    "Aur cultural committee ko 25 hoodies chahiye December ke pehle hafte tak. "
    "Ek aur baat, photography club wale 15 mugs order karna chahte hain farewell ke liye. "
    "Rate bata dijiye, dhanyavaad."
)


class VoiceTranscription(BaseModel):
    """Schema the LLM output must satisfy."""
    transcript: str = Field(min_length=1, max_length=5000)
    requests: List[str] = Field(default_factory=list, max_length=20)

    @field_validator("requests")
    @classmethod
    def _clean(cls, v: List[str]) -> List[str]:
        out = []
        for r in v:
            r = re.sub(r"\s+", " ", str(r)).strip()
            if 3 <= len(r) <= 300:
                out.append(r)
        return out


@dataclass
class VoiceResult:
    transcript: str
    requests: List[str]
    engine: str              # "gemini" | "demo_transcript"
    used_fallback: bool
    note: Optional[str] = None
    warnings: List[str] = field(default_factory=list)


# Sentence ends (optionally followed by a lead-in like "Ek aur baat,"), or a joining "aur"/"and also".
_SPLIT = re.compile(r"(?<=[.?!।])\s+(?:(?:ek aur baat|one more thing|also),?\s+)?|\s+(?:aur|and also)\s+", re.I)
_ITEM_WORDS = re.compile(r"t-?shirts?|tees?|hoodies?|mugs?|jerseys?|caps?|bottles?|polo", re.I)


def split_requests(transcript: str) -> List[str]:
    """Deterministic split of a transcript into request sentences that mention a product."""
    parts = [p.strip(" ,.") for p in _SPLIT.split(transcript) if p and p.strip(" ,.")]
    return [p for p in parts if _ITEM_WORDS.search(p) and len(p.split()) >= 3]


def demo_result(note: str) -> VoiceResult:
    return VoiceResult(DEMO_TRANSCRIPT, split_requests(DEMO_TRANSCRIPT), "demo_transcript", True, note)


def _gemini_transcribe(audio: bytes, mime_type: str) -> VoiceTranscription:
    prompt = (
        "Transcribe this customer voice note for an Indian print shop. It may be Hindi, Hinglish or English. "
        "Write the transcript in Latin script (Hinglish as spoken). Then list each distinct customer request "
        "(product, quantity, deadline) as its own short sentence. Do not invent anything not said. "
        'Return ONLY JSON: {"transcript": "...", "requests": ["...", "..."]}'
    )
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent"
        f"?key={settings.GEMINI_API_KEY}"
    )
    payload = {
        "contents": [{"parts": [
            {"text": prompt},
            {"inline_data": {"mime_type": mime_type, "data": base64.b64encode(audio).decode()}},
        ]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
    }
    with httpx.Client(timeout=25.0) as client:
        resp = client.post(url, json=payload)
        resp.raise_for_status()
        text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
    return VoiceTranscription(**json.loads(text))


def transcribe_voice_note(audio: Optional[bytes], mime_type: str = "audio/webm", use_demo: bool = False) -> VoiceResult:
    if use_demo or not audio:
        return demo_result("Using the pre-recorded demo voice note.")
    if len(audio) > MAX_AUDIO_BYTES:
        raise ValueError("Voice note is too large (max 8 MB).")
    if not settings.ai_available:
        return demo_result("AI transcription is off (no API key), so the demo transcript was used instead of your recording.")
    try:
        parsed = _gemini_transcribe(audio, mime_type)
    except (httpx.HTTPError, KeyError, IndexError, ValueError, json.JSONDecodeError, ValidationError) as e:
        logger.warning("Gemini transcription failed (%s); using demo transcript", e)
        return demo_result("Live transcription failed, so the demo transcript was used.")
    requests = parsed.requests or split_requests(parsed.transcript)
    return VoiceResult(parsed.transcript, requests, "gemini", False)
