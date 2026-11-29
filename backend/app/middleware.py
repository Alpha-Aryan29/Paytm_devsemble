"""Edge middleware: authentication, rate limits, request ids and security headers (pure ASGI).

Authentication: every /api/* route except PUBLIC_API needs "Authorization: Bearer <token>" from
/api/auth/login. The middleware REPLACES any client-sent X-Merchant-Id with the token's merchant,
so the existing ownership checks (resolve_merchant_id + per-resource checks) work on a verified
identity instead of a header anyone can set.
"""

import json
import logging
import re
import uuid
from typing import Iterable, Optional, Tuple

from app.config import settings
from app.security import RateLimiter, verify_token

log = logging.getLogger("mitra.http")

# Open without a session: sign-in, UI config, and the pure economics calculator (no stored data).
PUBLIC_API_PREFIXES: Tuple[str, ...] = ("/api/auth/login", "/api/config", "/api/economics/")
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
_REQ_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")

login_limiter = RateLimiter(settings.RATE_LIMIT_LOGIN_PER_MIN, 60)
public_write_limiter = RateLimiter(settings.RATE_LIMIT_PUBLIC_WRITES_PER_MIN, 60)

SECURITY_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"strict-origin-when-cross-origin"),
]


def _header(scope, name: bytes) -> Optional[str]:
    for k, v in scope.get("headers", []):
        if k == name:
            return v.decode("latin-1")
    return None


def client_ip(scope) -> str:
    """Behind one proxy (Railway / Cloud Run) the proxy appends the real client as the LAST hop."""
    fwd = _header(scope, b"x-forwarded-for")
    if fwd:
        return fwd.split(",")[-1].strip()
    client = scope.get("client")
    return client[0] if client else "unknown"


async def _json(send, status: int, body: dict, extra: Iterable[Tuple[bytes, bytes]] = ()) -> None:
    data = json.dumps(body).encode("utf-8")
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(data)).encode())]
    headers += list(extra)
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": data})


class EdgeMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        path: str = scope.get("path", "")
        method: str = scope.get("method", "GET").upper()
        incoming = _header(scope, b"x-request-id")
        rid = incoming if incoming and _REQ_ID.match(incoming) else uuid.uuid4().hex
        scope["mitra_request_id"] = rid
        base_headers = SECURITY_HEADERS + [(b"x-request-id", rid.encode())]

        async def send_wrapped(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {k.lower() for k, _ in headers}
                headers += [(k, v) for k, v in base_headers if k not in present]
                if path.startswith("/api/") and b"cache-control" not in present:
                    headers.append((b"cache-control", b"no-store"))
                message = {**message, "headers": headers}
            await send(message)

        if method == "OPTIONS":  # CORS preflight is answered by CORSMiddleware outside us
            return await self.app(scope, receive, send_wrapped)

        ip = client_ip(scope)
        if method == "POST" and path == "/api/auth/login" and not login_limiter.allow(ip):
            return await _json(send_wrapped, 429, {"detail": "Too many sign-in attempts. Try again in a minute."},
                               [(b"retry-after", b"60")])
        if method in WRITE_METHODS and path.startswith("/public/") and not public_write_limiter.allow(ip):
            return await _json(send_wrapped, 429, {"detail": "Too many requests. Please wait a minute and try again."},
                               [(b"retry-after", b"60")])

        if settings.AUTH_REQUIRE_TOKEN and path.startswith("/api/") and not path.startswith(PUBLIC_API_PREFIXES):
            auth = _header(scope, b"authorization") or ""
            merchant_id = verify_token(auth[7:].strip()) if auth[:7].lower() == "bearer " else None
            if merchant_id is None:
                return await _json(send_wrapped, 401, {"detail": "Sign in required (session missing or expired)."},
                                   [(b"www-authenticate", b"Bearer")])
            headers = [(k, v) for k, v in scope.get("headers", []) if k != b"x-merchant-id"]
            headers.append((b"x-merchant-id", str(merchant_id).encode()))
            scope = {**scope, "headers": headers}

        return await self.app(scope, receive, send_wrapped)
