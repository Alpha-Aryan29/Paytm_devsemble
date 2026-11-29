.PHONY: help install seed start start-backend start-frontend test reset-demo clean

help:
	@echo "MITRA - Paytm Merchant Growth AI"
	@echo ""
	@echo "Commands:"
	@echo "  make install        Install backend and frontend dependencies"
	@echo "  make seed           Seed SQLite database with merchant & synthetic signals"
	@echo "  make reset-demo     Reset DB to the demo state (reference numbers) and print the gate check"
	@echo "  make start          Start both backend and frontend servers"
	@echo "  make start-backend  Run FastAPI backend on http://localhost:8000"
	@echo "  make start-frontend Run Vite frontend on http://localhost:5173"
	@echo "  make test           Run backend tests"

install:
	cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
	cd frontend && npm install

seed:
	cd backend && .venv/bin/python app/seed.py

reset-demo:
	backend/.venv/bin/python scripts/reset_demo.py

start-backend:
	cd backend && .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

start-frontend:
	cd frontend && npm run dev

start:
	@echo "Starting MITRA Backend (port 8000) and Frontend (port 5173)..."
	@make -j 2 start-backend start-frontend

test:
	cd backend && .venv/bin/pytest -v
