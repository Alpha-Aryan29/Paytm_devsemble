# Paytm Mitra API for Cloud Run. Build context = repo root (the demo seed reads data/).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8080 \
    ENV=MOCK \
    DATABASE_URL=sqlite:////tmp/mitra.db \
    SEED_DEMO_ON_EMPTY=true \
    CORS_ALLOW_LAN=false \
    TTS_CACHE_DIR=/tmp/tts_cache

WORKDIR /srv
COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt

COPY backend/app backend/app
COPY data data

# Run as an unprivileged user
RUN useradd --create-home --uid 10001 mitra
USER mitra

WORKDIR /srv/backend
EXPOSE 8080
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
