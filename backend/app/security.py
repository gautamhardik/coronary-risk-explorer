"""HTTP hardening: per-client rate limiting, security headers and Content-Security-Policies."""
import ipaddress
import re
import secrets
import time
from collections import OrderedDict
from typing import Tuple

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}

# Everything that is not one of the two pages or the API docs: nothing may load or run if it is opened as a document.
DEFAULT_CSP = "default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"

# FastAPI's Swagger UI and ReDoc pages load their assets from these hosts and use inline scripts.
DOCS_CSP = "; ".join([
    "default-src 'none'",
    "script-src https://cdn.jsdelivr.net 'unsafe-inline'",
    "style-src https://cdn.jsdelivr.net https://fonts.googleapis.com 'unsafe-inline'",
    "font-src https://fonts.gstatic.com",
    "img-src 'self' data: https://fastapi.tiangolo.com https://cdn.redoc.ly",
    "connect-src 'self'",
    "worker-src blob:",
    "base-uri 'none'",
    "form-action 'none'",
    "frame-ancestors 'none'",
])

REQUEST_ID_RE = re.compile(r"[A-Za-z0-9._-]{1,64}")


def new_nonce() -> str:
    return secrets.token_urlsafe(18)


def page_csp(nonce: str) -> str:
    """The pages load only this site's own files; the inline import map and class switch carry the nonce."""
    return "; ".join([
        "default-src 'self'",
        f"script-src 'self' 'nonce-{nonce}'",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: blob:",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ])


def add_nonce(html: str, nonce: str) -> str:
    return html.replace("<script", f'<script nonce="{nonce}"')


def client_key(host: str) -> str:
    """Rate-limit key for a client address. One IPv6 subscriber controls a whole /64, so that prefix is the client."""
    try:
        address = ipaddress.ip_address(host.split("%", 1)[0])
    except ValueError:
        return host
    if address.version == 6:
        if address.ipv4_mapped:
            return str(address.ipv4_mapped)
        return str(ipaddress.ip_network((address, 64), strict=False))
    return str(address)


class RateLimiter:
    """Token bucket per client key: `per_minute` sustained, bursts up to a quarter of that (at least 10).
    In-memory and per process: with N workers the effective limit is N times higher, and a shared limit
    (e.g. at the reverse proxy) is the right tool beyond a single host. The least recently seen clients are
    forgotten beyond `max_clients`, so memory stays bounded whatever the traffic."""

    def __init__(self, per_minute: int, max_clients: int = 10_000):
        self.per_minute = per_minute
        self.max_clients = max_clients
        self.capacity = max(10, per_minute // 4)
        self.rate = per_minute / 60.0
        self.buckets: OrderedDict[str, Tuple[float, float]] = OrderedDict()

    def check(self, key: str) -> Tuple[bool, int]:
        """Returns (allowed, retry_after_seconds)."""
        if self.per_minute <= 0:
            return True, 0
        now = time.monotonic()
        tokens, stamp = self.buckets.get(key, (float(self.capacity), now))
        tokens = min(self.capacity, tokens + (now - stamp) * self.rate)
        allowed = tokens >= 1
        self.buckets[key] = (tokens - 1 if allowed else tokens, now)
        self.buckets.move_to_end(key)
        while len(self.buckets) > self.max_clients:
            self.buckets.popitem(last=False)
        return allowed, 0 if allowed else max(1, int((1 - tokens) / self.rate) + 1)
