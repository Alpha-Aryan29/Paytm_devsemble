from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.database import ensure_schema
from app.routers.opportunities import router as opportunities_router
from app.routers.campaigns import router as campaigns_router
from app.routers.public_storefront import router as public_router
from app.routers.auth import router as auth_router
from app.routers.economics_api import router as economics_router
from app.routers.payments import router as payments_router

@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Adds columns introduced after a local mitra.db was created (no-op on a fresh database).
    ensure_schema()
    if settings.SEED_DEMO_ON_EMPTY:
        _seed_if_empty()
    yield


def _seed_if_empty() -> None:
    """Hosted demo (Cloud Run): a fresh container starts with the canonical demo state."""
    from app.database import SessionLocal
    from app.demo_data import seed_demo
    from app.models.entities import Merchant

    db = SessionLocal()
    try:
        if db.query(Merchant).count() == 0:
            seed_demo(db)
    finally:
        db.close()


app = FastAPI(
    lifespan=lifespan,
    title=settings.APP_NAME,
    description="Paytm Merchant Growth AI MVP",
    version="0.1.0",
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_origin_regex=settings.cors_origin_regex,  # phones on the same Wi-Fi (CORS_ALLOW_LAN)
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include Routers
app.include_router(auth_router)
app.include_router(economics_router)
app.include_router(opportunities_router)
app.include_router(campaigns_router)
app.include_router(payments_router)
app.include_router(public_router)


@app.get("/health", tags=["System"])
def health_check():
    return {
        "status": "ok",
        "env": settings.ENV,
        "app": settings.APP_NAME,
    }


@app.get("/api/config", tags=["System"])
def public_config():
    """Non-secret runtime config for the UI: payment mode, AI availability, feature flags."""
    return {
        "env": settings.ENV,
        "payments": "MOCK",
        "ai_available": settings.ai_available,
        "features": settings.feature_flags(),
    }
