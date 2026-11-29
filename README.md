# Paytm Mitra — demand validation for small merchants

Paytm Mitra helps a small merchant validate demand before producing anything. X-RAY turns customer enquiries (WhatsApp, walk-ins, voice notes) into ranked opportunities with evidence; Studio turns one into a priced campaign with a what-if simulator; a public storefront collects reservations backed by a small UPI advance token (mocked); and a deterministic launch gate (demand, margin, cash, capacity, costs) decides when the campaign can launch and generates the production plan.

---

## Architecture & Guarantees (Hard Rules)

1. **Integer Paise Only**: All monetary values are stored and computed strictly as integer paise (1 INR = 100 paise). Float is strictly forbidden for money.
2. **Pure Python Deterministic Engine**: The LLM is restricted to text extraction and copy generation only. Pricing, break-even analysis, readiness scores, and approval calculations reside exclusively in `backend/app/engine/` as pure deterministic Python.
3. **Pydantic Validation & Evidence Checks**: Every AI output is validated against strict Pydantic schemas, and evidence IDs must exist in the database or the payload is rejected.
4. **Public Storefront Privacy**: Public endpoints never expose merchant margins, acquisition costs, or customer lists.
5. **Multi-Tenant Merchant Isolation**: Every merchant endpoint strictly enforces ownership (merchant A cannot access merchant B).
6. **Atomic & Idempotent Reservations**: Reservation creation is atomic (DB transactions) and idempotent (using idempotency keys).
7. **Mock Payment Adapter**: Payments are isolated behind a mock adapter clearly labeled as `ENV=MOCK` across the UI and API.
8. **Automated Testing**: All logic in `engine/` is accompanied by automated tests using `pytest`.
9. **Single Unified Backend**: A single FastAPI backend without microservice complexity.

---

## Project Structure

```
.
├── Makefile                # Unified lifecycle management
├── README.md               # Project documentation and guide
├── .env.example            # Root environment template
├── backend/                # FastAPI application
│   ├── app/
│   │   ├── main.py         # App factory, CORS, /health route
│   │   ├── config.py       # Pydantic Settings
│   │   ├── models/         # SQLAlchemy database models
│   │   ├── schemas/        # Pydantic schemas
│   │   ├── routers/        # API route handlers
│   │   ├── engine/         # Pure Python deterministic financial engine
│   │   ├── ai/             # LLM extraction & generation interfaces
│   │   └── services/       # Mock payments & business services
│   ├── tests/              # Pytest test suite
│   ├── requirements.txt    # Python dependencies
│   ├── .env.example        # Backend environment template
│   └── .venv/              # Python virtual environment
└── frontend/               # React + TypeScript + Vite + Tailwind
    ├── src/
    │   ├── components/     # UI components
    │   ├── pages/          # Application views
    │   ├── App.tsx         # Root component & React Router
    │   ├── main.tsx        # Entry point
    │   └── index.css       # Tailwind CSS directives
    ├── index.html
    ├── vite.config.ts
    ├── tailwind.config.js
    ├── postcss.config.js
    ├── tsconfig.json
    └── package.json
```

---

## Quickstart

### Prerequisites
- Python 3.9+
- Node.js 18+ and npm

### 1. Installation
Install all dependencies for both backend and frontend:
```bash
make install
```
Or manually:
```bash
# Backend
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env

# Frontend
cd ../frontend
npm install
```

**Windows (no `make`)**: use the PowerShell equivalent, e.g.
```powershell
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1 install
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1 test
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1 start
```

### 2. Configuration
Copy `.env.example` to `.env` in `backend/`:
```bash
cp backend/.env.example backend/.env
```
Default configuration:
```env
GEMINI_API_KEY=your_gemini_api_key_here
DATABASE_URL=sqlite:///./mitra.db
ENV=MOCK
```

### 3. Run the Applications

#### Option A: Run Both Together
```bash
make start
```

#### Option B: Run Individually
- **Backend (FastAPI)**:
  ```bash
  make start-backend
  # or: cd backend && .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
  ```
  Backend runs at: [http://localhost:8000](http://localhost:8000)
  API Documentation: [http://localhost:8000/docs](http://localhost:8000/docs)
  Health Check: [http://localhost:8000/health](http://localhost:8000/health)

- **Frontend (Vite + React)**:
  ```bash
  make start-frontend
  # or: cd frontend && npm run dev
  ```
  Frontend runs at: [http://localhost:5173](http://localhost:5173)

### 4. Running Tests
Run pytest across the backend test suite:
```bash
make test
# or: cd backend && .venv/bin/pytest -v
```
