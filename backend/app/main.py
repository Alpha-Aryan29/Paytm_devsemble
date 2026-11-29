from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import SessionLocal, ensure_schema
from app.routers.admin import router as admin_router
from app.routers.mitra_bridge import router as bridge_router
from app.routers.orders import router as orders_router
from app.routers.shops import router as shops_router
from app.seed import LODHA_LOCALITIES, seed_if_empty


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_schema()
    db = SessionLocal()
    try:
        seed_if_empty(db)
    finally:
        db.close()
    yield


app = FastAPI(lifespan=lifespan, title=settings.APP_NAME, version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_origin_regex=settings.cors_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(shops_router)
app.include_router(orders_router)
app.include_router(bridge_router)
app.include_router(admin_router)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "env": settings.ENV,
        "app": settings.APP_NAME,
        "mitra_api_base": settings.MITRA_API_BASE,
        "localities": LODHA_LOCALITIES,
    }
