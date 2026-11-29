from typing import Annotated, Optional

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

LAN_ORIGIN_REGEX = (
    r"^https?://(localhost|127\.0\.0\.1|10(\.\d{1,3}){3}|192\.168(\.\d{1,3}){2}"
    r"|172\.(1[6-9]|2\d|3[01])(\.\d{1,3}){2})(:\d{1,5})?$"
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "Mitra Local — Hyperlocal Neighborhood Marketplace"
    ENV: str = "MOCK"
    DATABASE_URL: str = "sqlite:///./mitra_local.db"
    MITRA_API_BASE: str = "http://localhost:8000"

    CORS_ORIGINS: Annotated[list[str], NoDecode] = [
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://localhost:4174",
        "http://127.0.0.1:4174",
    ]
    CORS_ALLOW_LAN: bool = True

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _split_origins(cls, v):
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @property
    def cors_origin_regex(self) -> Optional[str]:
        return LAN_ORIGIN_REGEX if self.CORS_ALLOW_LAN else None


settings = Settings()
