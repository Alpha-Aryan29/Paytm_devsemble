"""Premium soundbox voice: server-side key, auth, cache, timeout fallback. Never calls the network."""

import httpx
import pytest

from app.config import settings
from app.services import audio
from app.services.audio import ElevenLabsAdapter, normalize_for_tts
from tests.conftest import M1


@pytest.fixture(autouse=True)
def fresh_adapter():
    audio.reset_audio_adapter()
    yield
    audio.reset_audio_adapter()


@pytest.fixture
def voice_on(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "ENABLE_ELEVENLABS", True)
    monkeypatch.setattr(settings, "ELEVENLABS_API_KEY", "test-key-not-real")
    monkeypatch.setattr(settings, "TTS_CACHE_DIR", str(tmp_path / "tts"))


class FakeResp:
    def __init__(self, status, content=b""):
        self.status_code, self.content = status, content


def test_normalize_for_tts():
    assert normalize_for_tts("  नई  बुकिंग।\n\n2 T-shirt **₹998**  ") == "नई बुकिंग। 2 T-shirt ₹998"
    assert len(normalize_for_tts("a" * 1000)) == 200
    assert normalize_for_tts("\x00\x07") == ""


def test_off_by_default_returns_fallback(client):
    r = client.post("/api/soundbox/speak", json={"text": "Naya booking"}, headers=M1)
    assert r.status_code == 200 and r.json()["fallback"] is True
    assert client.get("/api/config").json()["premium_voice"] is False


def test_needs_a_merchant(client, voice_on):
    assert client.post("/api/soundbox/speak", json={"text": "hi"}).status_code == 401


def test_returns_mp3_and_caches(client, voice_on, monkeypatch):
    calls = []

    def fake_post(url, **kw):
        calls.append((url, kw["json"]["model_id"], kw["headers"]["xi-api-key"], kw["timeout"]))
        return FakeResp(200, b"ID3fake-mp3")

    monkeypatch.setattr(httpx, "post", fake_post)
    for _ in range(2):
        r = client.post("/api/soundbox/speak", json={"text": "नई बुकिंग। 2 T-shirt।", "lang": "hi"}, headers=M1)
        assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg" and r.content == b"ID3fake-mp3"
    assert len(calls) == 1  # second request served from the SHA-256 disk cache
    url, model, key, timeout = calls[0]
    assert settings.ELEVENLABS_SOUNDBOX_VOICE_ID in url and model == "eleven_v4_turbo"
    assert key == "test-key-not-real" and timeout == 3.5
    assert client.get("/api/config").json()["premium_voice"] is True
    assert "test-key" not in str(client.get("/api/config").json())  # key never reaches the browser


def test_timeout_tries_backup_model_then_falls_back(client, voice_on, monkeypatch):
    models = []

    def slow(url, **kw):
        models.append(kw["json"]["model_id"])
        raise httpx.ReadTimeout("slow")

    monkeypatch.setattr(httpx, "post", slow)
    r = client.post("/api/soundbox/speak", json={"text": "New booking"}, headers=M1)
    assert r.json()["fallback"] is True
    assert models == ["eleven_v4_turbo", "eleven_flash_v2_5"]


def test_quota_error_falls_back(client, voice_on, monkeypatch):
    monkeypatch.setattr(httpx, "post", lambda url, **kw: FakeResp(401))
    assert client.post("/api/soundbox/speak", json={"text": "x"}, headers=M1).json()["fallback"] is True


def test_cache_key_depends_on_text_and_voice(tmp_path):
    a = ElevenLabsAdapter("k", "voice1", ["m"], 1, tmp_path)
    b = ElevenLabsAdapter("k", "voice2", ["m"], 1, tmp_path)
    assert a._cache_path("hello", "en") != a._cache_path("hello!", "en")
    assert a._cache_path("hello", "en") != b._cache_path("hello", "en")
