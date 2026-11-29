# Paytm Mitra — demand validation for small merchants

Paytm Mitra helps a small merchant validate demand before producing anything. X-RAY turns customer enquiries (WhatsApp, walk-ins, voice notes) into ranked opportunities with evidence; Studio turns one into a priced campaign with a what-if simulator; a public storefront collects reservations backed by a small UPI advance token (mocked); and a deterministic launch gate (demand, margin, cash, capacity, costs) decides when the campaign can launch and generates the production plan.

The live demo script is in **[DEMO.md](DEMO.md)**.

---

## Architecture & Guarantees (Hard Rules)

1. **Integer Paise Only**: All monetary values are stored and computed strictly as integer paise (1 INR = 100 paise). Float is strictly forbidden for money.
2. **Pure Python Deterministic Engine**: The LLM is restricted to text extraction and copy generation only. Pricing, break-even analysis, readiness scores, and approval calculations reside exclusively in `backend/app/engine/` as pure deterministic Python.
3. **Pydantic Validation & Evidence Checks**: Every AI output is validated against strict Pydantic schemas, and evidence IDs must exist in the database or the payload is rejected.
4. **Public Storefront Privacy**: Public endpoints never expose merchant margins, acquisition costs, or customer lists.
5. **Multi-Tenant Merchant Isolation**: Every merchant endpoint requires the merchant identity and enforces ownership (merchant A cannot access merchant B).
6. **Atomic & Idempotent Reservations**: Spots are claimed with a single conditional database update (no overselling under concurrency), and idempotency keys make retries safe.
7. **Mock Payment Adapter**: Payments are a mock adapter clearly labeled `ENV=MOCK` / "Demo payment" in the UI and API. No real Paytm API is ever called.
8. **Automated Testing**: All logic in `engine/` and every router change is covered by `pytest`.
9. **Single Unified Backend**: A single FastAPI backend without microservice complexity.
10. **Offline-first AI**: Every AI feature (voice transcription, extraction, copy, Hindi translation, supplier wording) has a deterministic fallback, so the demo runs with no API key and no internet. AI text is rejected if it changes any number.
11. **Feature flags**: Each feature can be switched off in `backend/.env` before a demo (see Configuration).

---

## What's in the app

| Area | What it does |
|---|---|
| **X-RAY** (Opportunities) | Clusters and ranks enquiries into opportunities, each linked to its evidence. Add enquiries from a **WhatsApp chat export** or a **voice note** (Gemini when a key is set, else a demo transcript); new evidence is highlighted. |
| **Studio** | What-if sliders (price, variable cost, fixed cost, cancellation %) with live break-even, buffered target and a profit-vs-reservations chart. |
| **Storefront** `/c/<slug>` | Mobile-first public page: size and quantity, or a **group order** (rows or a pasted list); **mock Paytm UPI advance token** with QR; English/**हिंदी** switch. Never shows costs, margins or other customers. |
| **Launch gate** | Five deterministic checks (demand vs buffered target, margin, cash, capacity by deadline, costs verified), each failure with a fix, e.g. one-click **Extend deadline**. Updates every 3 s, with a **soundbox** alert for each paid booking. **Share kit**: WhatsApp message (EN/HI), `wa.me` link, QR, downloadable poster. |
| **After launch** | Production plan (batches by daily capacity), **supplier blank-stock order** from paid sizes with a WhatsApp link, and a contribution report. |

---

## Project Structure

```
.
├── DEMO.md                 # 3-minute demo script, setup, fallbacks
├── Makefile                # make install | test | reset-demo | start | demo | lan-url
├── scripts/
│   ├── dev.ps1             # Windows equivalent of the Makefile
│   └── reset_demo.py       # Reset the DB to the reference demo state and print the gate check
├── data/                   # Seed enquiries (CSV) and a sample WhatsApp chat export
├── backend/                # FastAPI
│   ├── app/
│   │   ├── engine/         # Pure Python, integer paise: economics, readiness gate, ranking, production plan
│   │   ├── ai/             # LLM text tasks + deterministic fallbacks (extract, discover, voice, copy, translate)
│   │   ├── services/       # Mock payments, WhatsApp parser, share kit
│   │   ├── routers/        # API: merchant /api/*, public /public/*
│   │   └── models/ schemas/ config.py demo_data.py auth.py
│   └── tests/              # pytest
└── frontend/               # React + TypeScript + Vite + Tailwind
    └── src/                # pages/, components/, lib/
```

---

## Quickstart

Prerequisites: Python 3.10+ (tested on 3.12) and Node.js 18+.

| Task | macOS / Linux | Windows (PowerShell) |
|---|---|---|
| Install | `make install` | `powershell -ExecutionPolicy Bypass -File scripts\dev.ps1 install` |
| Tests | `make test` | `powershell -ExecutionPolicy Bypass -File scripts\dev.ps1 test` |
| Reset demo data | `make reset-demo` | `powershell -ExecutionPolicy Bypass -File scripts\dev.ps1 reset-demo` |
| Dev servers (API :8000, app :5173) | `make start` | `powershell -ExecutionPolicy Bypass -File scripts\dev.ps1 start` |
| **Live demo** (build, serve on Wi-Fi, app :4173) | `make demo` | `powershell -ExecutionPolicy Bypass -File scripts\dev.ps1 demo` |

Login: `sharma@printstudio.com` / `sharma123`. API docs: http://localhost:8000/docs

### Phone on the same Wi-Fi
The backend listens on `0.0.0.0:8000` and accepts CORS from private-network origins (`CORS_ALLOW_LAN`).
The frontend calls the API on the same host it was loaded from (override with `VITE_API_BASE`).
`VITE_PUBLIC_BASE_URL` sets the storefront URL used in share links, QR codes and posters; the demo commands set it
to the laptop's Wi-Fi address automatically. `dev.ps1 lan-url` / `make lan-url` prints the phone URL.

---

## Configuration (`backend/.env`, see `backend/.env.example`)

| Variable | Default | Meaning |
|---|---|---|
| `ENV` | `MOCK` | Payment adapter label/guard. Payments are always mocked; `production` refuses mock payments. |
| `GEMINI_API_KEY` | empty | Enables Gemini for transcription, extraction, copy and translation. Empty = fully offline. |
| `AI_ENABLED` | `true` | Master switch for all Gemini calls. |
| `CORS_ORIGINS` | localhost :5173 / :4173 | Comma-separated extra allowed origins. |
| `CORS_ALLOW_LAN` | `true` | Allow private-network origins (phones on the same Wi-Fi). |
| `FEATURE_*` | `true` | Per-feature switches: `LIVE_DASHBOARD`, `UPI_TOKEN`, `SOUNDBOX`, `BULK_ORDER`, `VOICE`, `WHATSAPP_IMPORT`, `SHARE_KIT`, `SUPPLIER_MESSAGE`, `HINDI`, `AUTO_REFUND`, `WORKING_CAPITAL`, `SENDER_DEDUP`, `EVENT_DATE`. |
| `SECRET_KEY` | random per process | HMAC key for session tokens. **Set in production** so sessions survive restarts. |
| `TOKEN_TTL_SECONDS` | `43200` | Session length (12 h). |
| `AUTH_REQUIRE_TOKEN` | `true` | Merchant API requires a Bearer session token. |
| `RATE_LIMIT_LOGIN_PER_MIN` / `RATE_LIMIT_PUBLIC_WRITES_PER_MIN` | `10` / `30` | Per client IP. |
| `EXPOSE_API_DOCS` | `true` | Serve `/docs` and `/openapi.json`. |
| `SEED_DEMO_ON_EMPTY` | `false` | Seed the demo state when the database is empty (hosted demo). |
| `DATABASE_URL` | `sqlite:///./mitra.db` | Also accepts `postgres://…` / `postgresql://…` (psycopg 3). Use Postgres in production so data survives restarts. |
| `ENABLE_ELEVENLABS` + `ELEVENLABS_API_KEY` | off | Natural soundbox voice (server-side only; cached; 3.5 s timeout; browser voice fallback). |
| `ELEVENLABS_MODEL` / `ELEVENLABS_FALLBACK_MODEL` | `eleven_v4_turbo` / `eleven_flash_v2_5` | Verified against `/v1/models`. Voice: `ELEVENLABS_SOUNDBOX_VOICE_ID`. |

### Security model

- **Sign-in** returns an HMAC-SHA256 signed session token (expires after `TOKEN_TTL_SECONDS`). Every `/api/*` route except
  sign-in, `/api/config` and the pure economics calculator needs `Authorization: Bearer <token>`.
- The edge middleware (`backend/app/middleware.py`) **replaces** any client-sent `X-Merchant-Id` with the token's merchant,
  so the per-resource ownership checks (401 / 403) run on a verified identity.
- Passwords: PBKDF2-SHA256, 200k iterations, random per-user salt; constant-time comparison.
- Rate limits on sign-in and on public storefront writes (429 + `Retry-After`).
- Every response carries `X-Request-ID`, `X-Content-Type-Options`, `X-Frame-Options` and `Referrer-Policy`; `/api/*` is
  `Cache-Control: no-store`. Unhandled errors return a generic message plus the request id (details only in server logs).
- Public storefront endpoints never return costs, margins, budgets, credit or customer lists (tested).

## Deployment

| Part | Where | How |
|---|---|---|
| Frontend | Firebase Hosting (`paytm-mitra.web.app`) | `cd frontend && npm run build:firebase` then `firebase deploy --only hosting` from the repo root. API base comes from `frontend/.env.firebase`. |
| API | Railway, deployed with `railway up` from the repo root (root `Dockerfile`; also runs on Cloud Run) | Set `SECRET_KEY`, `CORS_ORIGINS=https://paytm-mitra.web.app,https://paytm-mitra.firebaseapp.com`, `CORS_ALLOW_LAN=false`, `SEED_DEMO_ON_EMPTY=true`. |

CI (`.github/workflows/ci.yml`) runs the backend tests and both frontend builds on every push and pull request.

**Known limits before real merchants:** SQLite resets when the hosted container restarts (move to Postgres via
`DATABASE_URL`); rate limits are per instance (use Redis or the platform's limiter when scaling out); payments are
mock-only by design (`ENV=MOCK`).
