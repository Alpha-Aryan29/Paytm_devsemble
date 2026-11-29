.PHONY: help install seed start start-backend start-frontend test reset-demo demo lan-url clean

# Wi-Fi IPv4 of this machine (macOS: en0/en1; Linux: first address from hostname -I)
LAN_IP := $(shell ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || hostname -I 2>/dev/null | awk '{print $$1}')

help:
	@echo "Paytm Mitra"
	@echo ""
	@echo "Commands:"
	@echo "  make install        Install backend and frontend dependencies"
	@echo "  make seed           Load the demo data into an empty database"
	@echo "  make reset-demo     Reset DB to the demo state (reference numbers) and print the gate check"
	@echo "  make start          Start both backend and frontend dev servers"
	@echo "  make start-backend  Run FastAPI backend on http://localhost:8000"
	@echo "  make start-frontend Run Vite frontend on http://localhost:5173"
	@echo "  make test           Run backend tests"
	@echo "  make demo           LIVE DEMO: reset data, build, serve on the Wi-Fi address (app :4173, API :8000)"
	@echo "  make lan-url        Print the storefront URL for phones on the same Wi-Fi"
	@echo ""
	@echo "Windows: powershell -ExecutionPolicy Bypass -File scripts\\dev.ps1 <target>"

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
	cd frontend && VITE_PUBLIC_BASE_URL=http://$(LAN_IP):5173 npm run dev

start:
	@echo "Starting backend (port 8000) and frontend (port 5173)..."
	@make -j 2 start-backend start-frontend

test:
	cd backend && .venv/bin/pytest -v

lan-url:
	@echo "Dashboard: http://localhost:4173   Phones: http://$(LAN_IP):4173/c/college-fest-tshirts"

demo:
	backend/.venv/bin/python scripts/reset_demo.py
	cd frontend && VITE_PUBLIC_BASE_URL=http://$(LAN_IP):4173 npm run build
	@echo "Dashboard: http://localhost:4173   Phones: http://$(LAN_IP):4173/c/college-fest-tshirts"
	@(cd backend && .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000) & (cd frontend && npm run preview)
