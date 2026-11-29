import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from app.config import settings
from app.database import ensure_schema
from app.middleware import EdgeMiddleware
from app.routers.opportunities import router as opportunities_router
from app.routers.campaigns import router as campaigns_router
from app.routers.public_storefront import router as public_router
from app.routers.auth import router as auth_router
from app.routers.economics_api import router as economics_router
from app.routers.payments import router as payments_router
from app.routers.soundbox import router as soundbox_router
from app.routers.supplier_quotes import router as supplier_quotes_router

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


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("mitra")

app = FastAPI(
    lifespan=lifespan,
    title=settings.APP_NAME,
    description="Paytm Merchant Growth AI MVP",
    version="0.2.0",
    docs_url="/docs" if settings.EXPOSE_API_DOCS else None,
    redoc_url="/redoc" if settings.EXPOSE_API_DOCS else None,
    openapi_url="/openapi.json" if settings.EXPOSE_API_DOCS else None,
)


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception):
    """Never leak internals; log with the request id so a report can be traced."""
    rid = request.scope.get("mitra_request_id", "-")
    log.exception("Unhandled error on %s %s (request_id=%s)", request.method, request.url.path, rid)
    return JSONResponse(status_code=500, content={"detail": "Something went wrong on our side.", "request_id": rid})


# Auth, rate limits, request ids, security headers. Added BEFORE CORS so CORS stays outermost
# and 401/429 responses still carry CORS headers.
app.add_middleware(EdgeMiddleware)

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
app.include_router(soundbox_router)
app.include_router(supplier_quotes_router)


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
        "premium_voice": settings.premium_voice_available,
        "features": settings.feature_flags(),
    }
