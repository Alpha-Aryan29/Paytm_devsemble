"""Tests for Mitra_Local: integer paise, shop onboarding, atomic stock, mock UPI, Mitra sync, and Super Admin."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.database import Base, get_db
from app.main import app
from app.routers.admin import ADMIN_EMAIL, ADMIN_KEY, ADMIN_PASSWORD
from app.seed import seed_if_empty
from app.services.bulk_parse import parse_bulk_products

ADMIN_HDR = {"X-Admin-Key": ADMIN_KEY}


@pytest.fixture
def db_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    seed_if_empty(session)
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture
def client(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def test_seed_lodha_heaven_shops_and_products(client):
    shops = client.get("/api/shops").json()
    assert len(shops) == 4
    assert any("Lodha Heaven" in s["locality"] for s in shops)
    products = client.get("/api/products").json()
    assert len(products) >= 15
    assert all(isinstance(p["price_paise"], int) and p["price_paise"] > 0 for p in products)


def test_shopkeeper_self_listing_and_add_product(client):
    new_shop = client.post(
        "/api/shops",
        json={
            "name": "Lodha Heaven Organic Dairy",
            "owner_name": "Rakesh Yadav",
            "phone": "9811223344",
            "locality": "Lodha Heaven · Phase 1",
            "address": "Shop 9, Tower D, Lodha Heaven",
            "category": "Kirana & Dairy",
            "eta_mins": 8,
            "paytm_upi_id": "lodhadairy.mock@paytm",
            "mitra_merchant_id": 1,
        },
    )
    assert new_shop.status_code == 201
    shop_id = new_shop.json()["id"]

    added = client.post(
        f"/api/shops/{shop_id}/products",
        json={
            "name": "A2 Desi Cow Milk",
            "category": "Dairy & Bread",
            "unit_label": "1 L",
            "price_paise": 9500,
            "mrp_paise": 11000,
            "stock_qty": 12,
            "emoji": "🥛",
        },
    )
    assert added.status_code == 201
    assert added.json()["price_paise"] == 9500


def test_bulk_paste_parser_exact_paise():
    parsed = parse_bulk_products("Amul Gold 500ml - ₹33.50, stock 15\nAashirvaad Atta 5kg - 245")
    assert len(parsed) == 2
    assert parsed[0].price_paise == 3350 and isinstance(parsed[0].price_paise, int)
    assert parsed[0].stock_qty == 15
    assert parsed[1].unit_label == "5kg" and parsed[1].price_paise == 24500


def test_atomic_order_stock_and_idempotent_mock_upi(client):
    products = client.get("/api/products?shop_id=1").json()
    milk = products[0]
    initial_stock = milk["stock_qty"]

    payload = {
        "shop_id": 1,
        "customer_name": "Priya Nair",
        "customer_phone": "9876543210",
        "locality": "Lodha Heaven · Phase 1",
        "delivery_address": "Tower B-704, Lodha Heaven",
        "items": [{"product_id": milk["id"], "qty": 2}],
        "idempotency_key": "idem-order-1",
    }
    res1 = client.post("/api/orders", json=payload)
    assert res1.status_code == 201
    order = res1.json()
    assert order["payment_status"] == "PENDING"
    assert order["total_paise"] == (milk["price_paise"] * 2) + (0 if milk["price_paise"] * 2 >= 9900 else 1500)

    # Idempotent replay returns same order without deducting stock twice
    res2 = client.post("/api/orders", json=payload)
    assert res2.status_code == 201
    assert res2.json()["order_code"] == order["order_code"]

    updated = client.get("/api/products?shop_id=1").json()[0]
    assert updated["stock_qty"] == initial_stock - 2

    # Mock UPI pay
    paid = client.post(f"/api/orders/{order['order_code']}/pay", json={"event_id": "EVT-TEST-1"})
    assert paid.status_code == 200
    assert paid.json()["payment_status"] == "PAID"
    assert paid.json()["order_status"] == "CONFIRMED"

    # Oversell rejected (within schema bound <= 50, exceeds remaining stock)
    too_many = client.post(
        "/api/orders",
        json={**payload, "items": [{"product_id": milk["id"], "qty": min(50, initial_stock)}], "idempotency_key": "idem-over"},
    )
    assert too_many.status_code == 409

    # Order status progression by shopkeeper
    packed = client.patch(f"/api/orders/{order['order_code']}/status", json={"order_status": "PACKING"})
    assert packed.status_code == 200
    assert packed.json()["order_status"] == "PACKING"


def test_production_env_blocks_mock_payment(client, monkeypatch):
    monkeypatch.setattr(settings, "ENV", "production")
    res = client.post("/api/orders/ML-FAKE/pay", json={"event_id": "x"})
    assert res.status_code == 403


def test_demand_request_queues_gracefully_when_mitra_offline(client, monkeypatch):
    from app.routers import mitra_bridge

    monkeypatch.setattr(mitra_bridge, "push_demand_to_mitra", lambda *a, **kw: (False, "Offline queued"))
    res = client.post(
        "/api/demand-requests",
        json={"query_text": "Sugar-free protein kulfi", "locality": "Lodha Heaven · Phase 1"},
    )
    assert res.status_code == 201
    assert res.json()["synced_to_mitra"] is False
    assert "Offline" in res.json()["sync_note"]


def test_super_admin_auth_moderation_and_overview(client):
    # Unauthenticated admin requests are rejected
    assert client.get("/api/admin/overview").status_code == 401
    assert client.get("/api/admin/shops").status_code == 401

    login = client.post("/api/admin/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert login.status_code == 200
    assert login.json()["token"] == ADMIN_KEY

    # Overview reflects seeded shops & products
    ov = client.get("/api/admin/overview", headers=ADMIN_HDR).json()
    assert ov["shops"]["total"] == 4
    assert ov["shops"]["approved"] == 4
    assert ov["products"]["total"] >= 15

    # Suspending shop #2 hides it and its products from public storefront
    sus = client.patch("/api/admin/shops/2", json={"approval_status": "SUSPENDED"}, headers=ADMIN_HDR)
    assert sus.status_code == 200
    assert sus.json()["approval_status"] == "SUSPENDED"

    public_shops = client.get("/api/shops").json()
    assert all(s["id"] != 2 for s in public_shops)
    public_products = client.get("/api/products").json()
    assert all(p["shop_id"] != 2 for p in public_products)

    # Admin still sees all 4 shops
    admin_shops = client.get("/api/admin/shops", headers=ADMIN_HDR).json()
    assert len(admin_shops) == 4

    # Re-approve shop #2 restores it
    restored = client.patch("/api/admin/shops/2", json={"approval_status": "APPROVED", "is_featured": True}, headers=ADMIN_HDR)
    assert restored.status_code == 200
    assert restored.json()["is_featured"] is True
    assert any(s["id"] == 2 for s in client.get("/api/shops").json())
