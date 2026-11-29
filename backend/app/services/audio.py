"""Soundbox voice: ElevenLabs text-to-speech behind an adapter, with a disk cache and a hard timeout.

Never on the critical path: any failure (no key, timeout, quota, network) returns None and the
browser falls back to its own speechSynthesis voice. The API key stays on the server.
"""

import hashlib
import logging
import re
import unicodedata
from pathlib import Path
from typing import Optional, Protocol

import httpx

from app.config import settings

log = logging.getLogger("mitra.audio")

MAX_TTS_CHARS = 200
ELEVENLABS_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"


def normalize_for_tts(text: str) -> str:
    """Speakable, bounded text: NFC, no control/symbol noise, single spaces, max 200 chars."""
    text = unicodedata.normalize("NFC", text or "")
    text = "".join(ch for ch in text if unicodedata.category(ch)[0] != "C" or ch in " \n")
    text = re.sub(r"[*_#`~<>|\\{}\[\]^]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:MAX_TTS_CHARS].rstrip()


class AudioAdapter(Protocol):
    name: str

    def synthesize(self, text: str, lang: str) -> Optional[bytes]: ...


class NoopAudioAdapter:
    name = "none"

    def synthesize(self, text: str, lang: str) -> Optional[bytes]:
        return None


class ElevenLabsAdapter:
    name = "elevenlabs"

    def __init__(self, api_key: str, voice_id: str, models: list[str], timeout_s: float, cache_dir: Optional[Path]):
        self.api_key, self.voice_id, self.models = api_key, voice_id, [m for m in models if m]
        self.timeout_s, self.cache_dir = timeout_s, cache_dir

    def _cache_path(self, text: str, lang: str) -> Optional[Path]:
        if not self.cache_dir:
            return None
        digest = hashlib.sha256(f"{self.voice_id}|{','.join(self.models)}|{lang}|{text}".encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.mp3"

    def synthesize(self, text: str, lang: str) -> Optional[bytes]:
        path = self._cache_path(text, lang)
        if path and path.is_file():
            return path.read_bytes()
        for model in self.models:
            try:
                r = httpx.post(
                    ELEVENLABS_URL.format(voice_id=self.voice_id),
                    params={"output_format": "mp3_44100_64"},
                    headers={"xi-api-key": self.api_key, "accept": "audio/mpeg"},
                    # Language is auto-detected (Devanagari -> Hindi); not every model accepts language_code.
                    json={"text": text, "model_id": model},
                    timeout=self.timeout_s,
                )
            except httpx.HTTPError as e:
                log.warning("ElevenLabs %s failed: %s", model, type(e).__name__)
                continue
            if r.status_code == 200 and r.content:
                if path:
                    try:
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_bytes(r.content)
                    except OSError:
                        pass  # cache is best-effort
                return r.content
            # Quota, auth or model error -> try the next model, then give up (browser voice takes over)
            log.warning("ElevenLabs %s returned %s", model, r.status_code)
        return None


_adapter: Optional[AudioAdapter] = None


def get_audio_adapter() -> AudioAdapter:
    global _adapter
    if _adapter is None:
        if settings.premium_voice_available:
            _adapter = ElevenLabsAdapter(
                api_key=(settings.ELEVENLABS_API_KEY or "").strip(),
                voice_id=settings.ELEVENLABS_SOUNDBOX_VOICE_ID,
                models=[settings.ELEVENLABS_MODEL, settings.ELEVENLABS_FALLBACK_MODEL],
                timeout_s=settings.ELEVENLABS_TIMEOUT_S,
                cache_dir=Path(settings.TTS_CACHE_DIR) if settings.TTS_CACHE_DIR else None,
            )
        else:
            _adapter = NoopAudioAdapter()
    return _adapter


def reset_audio_adapter() -> None:
    global _adapter
    _adapter = None
