"""Phones on the same Wi-Fi can reach the API (CORS for private-network origins only)."""

import pytest

from app.config import Settings


def _preflight(client, origin):
    return client.options("/public/campaigns/x", headers={
        "Origin": origin, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"})


@pytest.mark.parametrize("origin", ["http://10.2.31.91:4173", "http://192.168.1.5:5173", "http://172.20.0.4:4173",
                                    "http://localhost:4173"])
def test_lan_origins_allowed(client, origin):
    r = _preflight(client, origin)
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == origin


@pytest.mark.parametrize("origin", ["http://evil.com", "http://10.2.31.91.evil.com", "http://172.32.0.1:4173",
                                    "https://192.168.1.5.nip.io"])
def test_other_origins_refused(client, origin):
    assert "access-control-allow-origin" not in _preflight(client, origin).headers


def test_cors_origins_accepts_comma_separated_env(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "http://a.test:5173, http://b.test:4173")
    assert Settings().CORS_ORIGINS == ["http://a.test:5173", "http://b.test:4173"]


def test_lan_regex_can_be_switched_off():
    assert Settings(CORS_ALLOW_LAN=False).cors_origin_regex is None
