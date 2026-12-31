import re
import threading
import time
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from .config import settings

# (pattern, max_requests, window_seconds)
RULES: list[tuple[re.Pattern[str], int, int]] = [
    (re.compile(r"^/api/auth/(login|2fa/verify)$"), 15, 300),
    (re.compile(r"^/api/auth/2fa/"), 40, 300),
    (re.compile(r"^/api/auth/(register|forgot-password|resend-verification|reset-password|verify-email)$"), 60, 300),
    (re.compile(r"^/api/auth/"), 120, 300),
    (re.compile(r"^/api/payments$"), 20, 600),
    (re.compile(r"^/api/contact$"), 5, 600),
    (re.compile(r"^/api/admin/.*/export$"), 20, 300),
    (re.compile(r"^/api/"), 600, 60),
]


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app) -> None:
        super().__init__(app)
        self._hits: dict[tuple[str, int], deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._last_prune = time.monotonic()

    def _prune(self, now: float) -> None:
        if now - self._last_prune < 60:
            return
        self._last_prune = now
        with self._lock:
            stale = [key for key, q in self._hits.items() if not q or now - q[-1] > 600]
            for key in stale:
                self._hits.pop(key, None)

    async def dispatch(self, request: Request, call_next):
        if not settings.rate_limit_enabled or request.method == "OPTIONS":
            return await call_next(request)
        path = request.url.path
        if not path.startswith("/api/"):
            return await call_next(request)

        rule_index = 0
        limit, window = RULES[-1][1], RULES[-1][2]
        for idx, (pattern, max_req, seconds) in enumerate(RULES):
            if pattern.match(path):
                rule_index, limit, window = idx, max_req, seconds
                break

        ip = (request.headers.get("x-forwarded-for", "") or "").split(",")[0].strip()
        if not ip:
            ip = request.client.host if request.client else "unknown"
        key = (ip, rule_index)
        now = time.monotonic()
        self._prune(now)
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] > window:
                hits.popleft()
            if len(hits) >= limit:
                retry_after = max(1, int(window - (now - hits[0])))
                return JSONResponse(
                    status_code=429,
                    content={"detail": {"code": "RATE_LIMITED", "message": "Too many requests. Please wait a moment and try again.", "fields": {}}},
                    headers={"Retry-After": str(retry_after)},
                )
            hits.append(now)
        return await call_next(request)
