"""Supplier blank-stock order, production plan and contribution report (all deterministic)."""

from datetime import date
from urllib.parse import unquote

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.ai.supplier_copy as supplier_copy
from app.config import settings
from app.database import Base, get_db
from app.demo_data import DEMO_SLUG, seed_demo
from app.engine.economics import contribution_report
from app.engine.production_plan import (
    blanks_needed_by,
    build_supplier_order,
    generate_production_plan,
    required_tokens,
    supplier_message,
)
from app.main import app
from app.models.entities import Merchant, hash_password

M1 = {"X-Merchant-Id": "1"}
NEEDED = date(2026, 12, 3)


def _res(units, sizes=None, status="CONFIRMED"):
    return {"units_reserved": units, "sizes": sizes, "status": status}


# --- engine ---------------------------------------------------------------------

def test_supplier_order_counts_paid_sizes_only():
    rows = [_res(2, {"M": 2}), _res(3, {"S": 1, "L": 2}), _res(5, {"XL": 5}, status="PENDING_PAYMENT"),
            _res(4, {"M": 4}, status="CANCELLED")]
    order = build_supplier_order(rows, "Black Cotton Tee", NEEDED)
    assert order.total_units == 5
    assert order.sizes == {"S": 1, "M": 2, "L": 2}       # ordered S..XXL, unpaid/cancelled excluded
    assert order.unsized_units == 0


def test_supplier_order_flags_units_without_sizes():
    order = build_supplier_order([_res(3, {"M": 1}), _res(2, None)], "Tee", NEEDED)
    assert order.unsized_units == 4
    assert order.size_line() == "M 1, size TBC 4"


def test_supplier_order_requires_paid_units():
    with pytest.raises(ValueError):
        build_supplier_order([_res(2, {"M": 2}, status="PENDING_PAYMENT")], "Tee", NEEDED)


def test_supplier_message_reference_case():
    rows = [_res(10, {"S": 10}), _res(20, {"M": 20}), _res(20, {"L": 20}), _res(10, {"XL": 10})]
    order = build_supplier_order(rows, "black cotton shirts", NEEDED)
    msg = supplier_message(order, "Sharma Print Studio")
    assert "60 blank black cotton shirts: S 10, M 20, L 20, XL 10." in msg
    assert "Needed by Thu 03 Dec 2026" in msg
    assert all(tok in msg for tok in required_tokens(order))


def test_plan_sized_from_paid_units_and_daily_capacity():
    plan = generate_production_plan({"id": 1, "reserved_units": 80}, {"is_approved": True, "capacity_snapshot": 50,
                                     "unit_cost_paise_snapshot": 22_000}, {"capacity_per_day": 50},
                                    start_date=date(2026, 12, 1), total_units=60)
    batches = [t.units for t in plan.tasks if t.task_type == "PRINT_BATCH"]
    assert batches == [50, 10]
    assert blanks_needed_by(plan) == date(2026, 12, 3)   # order blanks, design proof, then print
    assert plan.total_material_cost_paise == 60 * 22_000


def test_contribution_report_reference_numbers():
    r = contribution_report(60, 49_900, 22_000, 500_000, tokens_collected_paise=300_000)
    assert r["revenue_paise"] == 2_994_000
    assert r["net_contribution_paise"] == 1_174_000      # ₹11,740
    assert r["balance_due_at_pickup_paise"] == 2_694_000


# --- LLM polish guard ---------------------------------------------------------------

def _enable_ai(monkeypatch):
    monkeypatch.setattr(settings, "AI_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "k")
    supplier_copy._CACHE.clear()


def test_polish_rejected_if_a_number_changes(monkeypatch):
    _enable_ai(monkeypatch)
    monkeypatch.setattr(supplier_copy, "_ask_gemini", lambda m: "Bhaiya 65 blank shirts chahiye: S 10, M 25")
    text, source = supplier_copy.polish_supplier_message("60 blank: S 10, M 20", ["60", "S 10", "M 20"])
    assert source == "template" and text == "60 blank: S 10, M 20"


def test_polish_accepted_when_numbers_kept(monkeypatch):
    _enable_ai(monkeypatch)
    monkeypatch.setattr(supplier_copy, "_ask_gemini", lambda m: "Namaste bhaiya! 60 blank chahiye: S 10, M 20. Dhanyavaad")
    text, source = supplier_copy.polish_supplier_message("60 blank: S 10, M 20", ["60", "S 10", "M 20"])
    assert source == "ai" and text.startswith("Namaste bhaiya")


def test_polish_offline_uses_template():
    assert supplier_copy.polish_supplier_message("x 1", ["1"]) == ("x 1", "template")


# --- API: the full reference story ----------------------------------------------------

@pytest.fixture
def demo_client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    seed_demo(db)
    db.add(Merchant(id=2, name="Gupta", email="g@x.com", hashed_password=hash_password("p"),
                    capabilities=[], capacity_per_day=50, budget_paise=1))
    db.commit()
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()
    db.close()
    engine.dispose()


def _book_phone_demo(client):
    code = client.post(f"/public/campaigns/{DEMO_SLUG}/reservations", json={
        "customer_name": "Riya", "customer_phone": "9000000001", "units": 2, "size": "M",
        "idempotency_key": "phone-1", "consent": True}).json()["voucher_code"]
    client.post(f"/public/campaigns/{DEMO_SLUG}/reservations/{code}/pay", json={"event_id": "evt-phone-1"})


def test_production_plan_reference_story(demo_client):
    c = demo_client
    _book_phone_demo(c)
    assert c.get("/api/campaigns/1/production-plan", headers=M1).status_code == 409   # not launched yet
    assert c.post("/api/campaigns/1/launch", headers=M1).status_code == 400            # 60 > capacity 50
    c.patch("/api/campaigns/1", headers=M1, json={"production_days": 2})               # extend deadline
    assert c.post("/api/campaigns/1/launch", headers=M1).status_code == 200

    body = c.get("/api/campaigns/1/production-plan", headers=M1).json()
    assert body["paid_units"] == 60
    assert body["capacity_per_day"] == 50                                             # per-day, not 100
    assert [t["units"] for t in body["tasks"] if t["task_type"] == "PRINT_BATCH"] == [50, 10]
    s = body["supplier"]
    assert s["sizes"] == {"S": 10, "M": 20, "L": 20, "XL": 10}
    assert s["message_source"] == "template"
    assert "60 blank" in s["message"] and "S 10, M 20, L 20, XL 10" in s["message"]
    assert unquote(s["whatsapp_url"].split("text=", 1)[1]) == s["message"]
    assert body["report"]["net_contribution_paise"] == 1_174_000


def test_production_plan_ownership_and_flag(demo_client, monkeypatch):
    c = demo_client
    _book_phone_demo(c)
    c.patch("/api/campaigns/1", headers=M1, json={"production_days": 2})
    c.post("/api/campaigns/1/launch", headers=M1)
    assert c.get("/api/campaigns/1/production-plan", headers={"X-Merchant-Id": "2"}).status_code == 403
    monkeypatch.setattr(settings, "FEATURE_SUPPLIER_MESSAGE", False)
    assert c.get("/api/campaigns/1/production-plan", headers=M1).json()["supplier"] is None
