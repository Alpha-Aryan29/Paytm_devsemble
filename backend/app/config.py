from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "MITRA Merchant Growth AI"
    # ENV only controls the payment adapter label/guard. Payments are always MOCK in this MVP.
    ENV: str = "MOCK"
    DATABASE_URL: str = "sqlite:///./mitra.db"

    # --- AI (text extraction / copy only; never pricing or approval) ---
    # Gemini is used only when AI_ENABLED and a key is present; otherwise deterministic fallbacks.
    AI_ENABLED: bool = True
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "gemini-2.5-flash"

    # Comma-separated in .env, e.g. CORS_ORIGINS=http://localhost:5173,http://192.168.1.5:5173
    CORS_ORIGINS: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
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

    @property
    def ai_available(self) -> bool:
        return bool(self.AI_ENABLED and self.GEMINI_API_KEY)

    def feature_flags(self) -> dict[str, bool]:
        return {
            name[len("FEATURE_"):].lower(): getattr(self, name)
            for name in type(self).model_fields
            if name.startswith("FEATURE_")
        }


settings = Settings()
