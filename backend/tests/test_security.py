"""Session tokens, header spoofing, password hashing, rate limits, error hygiene."""

import hashlib

import pytest

from app.config import settings
from app.middleware import client_ip, login_limiter
from app.security import RateLimiter, hash_password, issue_token, verify_password, verify_token
from tests.conftest import make_campaign


@pytest.fixture
def auth_on(monkeypatch):
    monkeypatch.setattr(settings, "AUTH_REQUIRE_TOKEN", True)


def login(client, email="sharma@printstudio.com", pw="pw"):
    return client.post("/api/auth/login", json={"email": email, "password": pw})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


# --- tokens ----------------------------------------------------------------

def test_token_roundtrip_expiry_and_tamper():
    t = issue_token(7, ttl_seconds=60, now=1_000)
    assert verify_token(t, now=1_030) == 7
    assert verify_token(t, now=1_061) is None  # expired
    payload, sig = t.split(".")
    forged = issue_token(8, ttl_seconds=60, now=1_000).split(".")[0] + "." + sig
    assert verify_token(forged, now=1_030) is None  # payload swapped, signature kept
    for junk in ("", "abc", "a.b", "....", t + "x"):
        assert verify_token(junk, now=1_030) is None


# --- API -------------------------------------------------------------------

def test_merchant_api_needs_a_session(client, db_session, auth_on):
    c = make_campaign(db_session)
    url = f"/api/campaigns/{c.id}/reservations"
    assert client.get(url).status_code == 401
    # The old attack: setting the header by hand no longer works.
    assert client.get(url, headers={"X-Merchant-Id": "1"}).status_code == 401
    assert client.get(url, headers=bearer("forged.token")).status_code == 401


def test_login_token_unlocks_only_own_data(client, db_session, auth_on):
    c = make_campaign(db_session)
    r = login(client)
    assert r.status_code == 200 and r.json()["token_type"] == "Bearer" and r.json()["expires_in"] > 0
    tok = r.json()["token"]
    assert not tok.startswith("mock_token")
    assert client.get(f"/api/campaigns/{c.id}/reservations", headers=bearer(tok)).status_code == 200

    # Merchant 2 with a valid session cannot read merchant 1, even by also claiming X-Merchant-Id: 1
    tok2 = issue_token(2)
    r = client.get(f"/api/campaigns/{c.id}/reservations", headers={**bearer(tok2), "X-Merchant-Id": "1"})
    assert r.status_code == 403


def test_public_and_open_routes_need_no_session(client, db_session, auth_on):
    c = make_campaign(db_session)
    assert client.get("/api/config").status_code == 200
    assert client.get(f"/public/campaigns/{c.slug}").status_code == 200
    assert client.get("/health").status_code == 200
    assert client.options("/api/campaigns", headers={
        "Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"}).status_code == 200


def test_wrong_password_and_unknown_user_look_the_same(client):
    a = login(client, pw="nope")
    b = login(client, email="nobody@example.com")
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


# --- passwords -------------------------------------------------------------

def test_passwords_are_salted_and_legacy_hashes_still_work():
    h1, h2 = hash_password("sharma123"), hash_password("sharma123")
    assert h1 != h2 and h1.startswith("pbkdf2_sha256$")
    assert verify_password("sharma123", h1) and not verify_password("wrong", h1)
    legacy = hashlib.pbkdf2_hmac("sha256", b"pw", b"mitra_mock_salt", 100_000).hex()
    assert verify_password("pw", legacy) and not verify_password("px", legacy)
    assert not verify_password("pw", "") and not verify_password("pw", "pbkdf2_sha256$bad")


# --- rate limits, headers, errors ------------------------------------------

def test_login_is_rate_limited(client):
    for _ in range(settings.RATE_LIMIT_LOGIN_PER_MIN):
        login(client, pw="nope")
    r = login(client, pw="nope")
    assert r.status_code == 429 and r.headers["retry-after"] == "60"
    login_limiter.reset()


def test_rate_limiter_window():
    rl = RateLimiter(2, 60)
    assert rl.allow("ip", 0) and rl.allow("ip", 1) and not rl.allow("ip", 2)
    assert rl.allow("other", 2)
    assert rl.allow("ip", 61)  # window slid past the first hit


def test_client_ip_uses_the_proxy_appended_hop():
    scope = {"headers": [(b"x-forwarded-for", b"6.6.6.6, 203.0.113.9")], "client": ("10.0.0.1", 1)}
    assert client_ip(scope) == "203.0.113.9"  # a client-forged first entry is ignored
    assert client_ip({"headers": [], "client": ("10.0.0.1", 1)}) == "10.0.0.1"


def test_security_headers_and_request_id(client):
    r = client.get("/api/config", headers={"X-Request-ID": "trace-12345678"})
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["x-request-id"] == "trace-12345678"
    assert r.headers["cache-control"] == "no-store"
    assert len(client.get("/health", headers={"X-Request-ID": "bad id!"}).headers["x-request-id"]) == 32


def test_unhandled_errors_do_not_leak_internals(db_session):
    from fastapi.testclient import TestClient
    from app.main import app

    @app.get("/api/config/_boom_for_test")
    def boom():
        raise RuntimeError("secret internal detail")

    try:
        r = TestClient(app, raise_server_exceptions=False).get("/api/config/_boom_for_test")
        assert r.status_code == 500 and "secret" not in r.text and r.json()["request_id"]
    finally:
        app.router.routes = [rt for rt in app.router.routes if getattr(rt, "path", "") != "/api/config/_boom_for_test"]
