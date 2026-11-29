from typing import Annotated, Optional

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Private-network origins (phones on the same Wi-Fi as the demo laptop), any port.
LAN_ORIGIN_REGEX = (
    r"^https?://(localhost|127\.0\.0\.1|10(\.\d{1,3}){3}|192\.168(\.\d{1,3}){2}"
    r"|172\.(1[6-9]|2\d|3[01])(\.\d{1,3}){2})(:\d{1,5})?$"
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "MITRA Merchant Growth AI"
    # ENV only controls the payment adapter label/guard. Payments are always MOCK in this MVP.
    ENV: str = "MOCK"
    DATABASE_URL: str = "sqlite:///./mitra.db"
    # Hosted demo: seed the canonical demo state when the database is empty (Dockerfile sets true)
    SEED_DEMO_ON_EMPTY: bool = False

    # --- Security ---
    # HMAC key for session tokens. Set it in production; unset = random per process (sessions end on restart).
    SECRET_KEY: Optional[str] = None
    TOKEN_TTL_SECONDS: int = 12 * 60 * 60
    # Merchant API (/api/*) requires a Bearer token from /api/auth/login; X-Merchant-Id is derived from it.
    AUTH_REQUIRE_TOKEN: bool = True
    # Per client IP, per minute (in-memory, per instance)
    RATE_LIMIT_LOGIN_PER_MIN: int = 10
    RATE_LIMIT_PUBLIC_WRITES_PER_MIN: int = 30
    # Serve /docs and /openapi.json (switch off in production if the API should not be browsable)
    EXPOSE_API_DOCS: bool = True

    # --- Soundbox premium voice (ElevenLabs). Key stays server-side; browser voice is the fallback. ---
    ENABLE_ELEVENLABS: bool = False
    ELEVENLABS_API_KEY: Optional[str] = None
    ELEVENLABS_SOUNDBOX_VOICE_ID: str = "P1bg08DkjqiVEzOn76yG"
    # Verified against /v1/models on 2026-11-29: both support Hindi; turbo/flash cost 0.5x per character.
    ELEVENLABS_MODEL: str = "eleven_v4_turbo"
    ELEVENLABS_FALLBACK_MODEL: str = "eleven_flash_v2_5"
    ELEVENLABS_TIMEOUT_S: float = 3.5
    TTS_CACHE_DIR: Optional[str] = "./.tts_cache"
    RATE_LIMIT_TTS_PER_MIN: int = 30

    # --- AI (text extraction / copy only; never pricing or approval) ---
    # Gemini is used only when AI_ENABLED and a key is present; otherwise deterministic fallbacks.
    AI_ENABLED: bool = True
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "gemini-2.5-flash"

    # Comma-separated in .env, e.g. CORS_ORIGINS=http://localhost:5173,http://192.168.1.5:5173
    CORS_ORIGINS: Annotated[list[str], NoDecode] = [
        "http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:4173", "http://127.0.0.1:4173",
    ]
    # Allow any device on private LAN ranges to reach the dev server (phone demo on same Wi-Fi).
    CORS_ALLOW_LAN: bool = True

    # --- Feature flags: switch a broken feature off before the demo ---
    FEATURE_LIVE_DASHBOARD: bool = True
    FEATURE_UPI_TOKEN: bool = True
    FEATURE_SOUNDBOX: bool = True
    FEATURE_BULK_ORDER: bool = True
    FEATURE_VOICE: bool = True
    FEATURE_WHATSAPP_IMPORT: bool = True
    FEATURE_SHARE_KIT: bool = True
    FEATURE_SUPPLIER_MESSAGE: bool = True
    FEATURE_HINDI: bool = True
    # Deadline auto-refund of advance tokens when the launch gate fails (+ storefront guarantee badge)
    FEATURE_AUTO_REFUND: bool = True
    # Demo working-capital offer when paid demand is proven but the cash gate fails (no real lending API)
    FEATURE_WORKING_CAPITAL: bool = True
    # X-RAY: count distinct customers (hashed senders), not just messages
    FEATURE_SENDER_DEDUP: bool = True
    # X-RAY: read the event date from enquiries and suggest a booking cutoff
    FEATURE_EVENT_DATE: bool = True
    # After launch: demo supplier quote arrives as a notification; merchant approves/rejects it
    FEATURE_SUPPLIER_QUOTE: bool = True

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _split_origins(cls, v):
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @property
    def cors_origin_regex(self) -> Optional[str]:
        return LAN_ORIGIN_REGEX if self.CORS_ALLOW_LAN else None

    @property
    def premium_voice_available(self) -> bool:
        key = (self.ELEVENLABS_API_KEY or "").strip()
        return bool(self.ENABLE_ELEVENLABS and key and not key.lower().startswith(("your_", "your-", "<", "changeme", "xxx")))

    @property
    def ai_available(self) -> bool:
        key = (self.GEMINI_API_KEY or "").strip()
        # A copied placeholder (e.g. "your_gemini_api_key_here") must not trigger dozens of failing calls.
        placeholder = not key or key.lower().startswith(("your_", "your-", "<", "changeme", "xxx"))
        return bool(self.AI_ENABLED and not placeholder)

    def feature_flags(self) -> dict[str, bool]:
        return {
            name[len("FEATURE_"):].lower(): getattr(self, name)
            for name in type(self).model_fields
            if name.startswith("FEATURE_")
        }


settings = Settings()
