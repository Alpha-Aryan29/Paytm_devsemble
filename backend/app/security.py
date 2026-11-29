"""Session tokens, password hashing and rate limiting (standard library only).

Tokens: "<payload>.<signature>", payload = base64url JSON {sub, iat, exp}, signature = HMAC-SHA256
with SECRET_KEY. If SECRET_KEY is not configured a random per-process key is used, so tokens stay
unforgeable but are invalidated on restart (set SECRET_KEY in production for stable sessions).

Passwords: "pbkdf2_sha256$<iterations>$<salt>$<hash>" with a random per-user salt. Hashes from the
earlier fixed-salt scheme still verify, so existing databases keep working.
"""

import base64
import hashlib
import hmac
import json
import logging
import secrets
import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Optional

from app.config import settings

log = logging.getLogger("mitra.security")

PBKDF2_ITERATIONS = 200_000
_LEGACY_SALT = "mitra_mock_salt"

_secret: Optional[bytes] = None


def _key() -> bytes:
    global _secret
    if settings.SECRET_KEY:
        return settings.SECRET_KEY.encode("utf-8")
    if _secret is None:
        _secret = secrets.token_bytes(32)
        log.warning("SECRET_KEY is not set: using a random per-process key (sessions end on restart).")
    return _secret


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def issue_token(merchant_id: int, ttl_seconds: Optional[int] = None, now: Optional[int] = None) -> str:
    now = int(now if now is not None else time.time())
    ttl = int(ttl_seconds if ttl_seconds is not None else settings.TOKEN_TTL_SECONDS)
    payload = _b64(json.dumps({"sub": int(merchant_id), "iat": now, "exp": now + ttl}, separators=(",", ":")).encode())
    sig = _b64(hmac.new(_key(), payload.encode("ascii"), hashlib.sha256).digest())
    return f"{payload}.{sig}"


def verify_token(token: str, now: Optional[int] = None) -> Optional[int]:
    """Merchant id for a valid, unexpired token; otherwise None."""
    try:
        payload, sig = token.split(".", 1)
        expected = _b64(hmac.new(_key(), payload.encode("ascii"), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected):
            return None
        data = json.loads(_unb64(payload))
        if int(data["exp"]) < int(now if now is not None else time.time()):
            return None
        sub = int(data["sub"])
        return sub if sub > 0 else None
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ITERATIONS).hex()
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    if not stored:
        return False
    if stored.startswith("pbkdf2_sha256$"):
        try:
            _, iters, salt, digest = stored.split("$", 3)
            calc = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), int(iters)).hex()
        except ValueError:
            return False
        return hmac.compare_digest(calc, digest)
    legacy = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), _LEGACY_SALT.encode("utf-8"), 100_000).hex()
    return hmac.compare_digest(legacy, stored)


class RateLimiter:
    """Sliding-window limiter per key (client IP). In-memory: one per process/instance."""

    def __init__(self, limit: int, window_seconds: int):
        self.limit, self.window = limit, window_seconds
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, now: Optional[float] = None) -> bool:
        now = now if now is not None else time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= now - self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            if len(self._hits) > 10_000:  # bound memory under a flood of distinct keys
                for k in [k for k, v in self._hits.items() if not v][:5_000]:
                    del self._hits[k]
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()
