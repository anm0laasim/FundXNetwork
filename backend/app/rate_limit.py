import asyncio
import hashlib
import math
import re
import time
from datetime import datetime, timezone

from fastapi import Request
from fastapi.responses import JSONResponse
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from starlette.middleware.base import BaseHTTPMiddleware

from .config import settings
from .db import db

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
    @staticmethod
    def _client_ip(request: Request) -> str:
        # Vercel supplies x-real-ip from the edge. Never key limits from the
        # first x-forwarded-for value, which clients can spoof.
        raw = request.headers.get("x-real-ip", "").strip()
        if raw:
            return raw[:100]
        return request.client.host if request.client else "unknown"

    @staticmethod
    def _increment(key: str, expires_at: datetime) -> int:
        try:
            document = db.rate_limits.find_one_and_update(
                {"_id": key},
                {"$inc": {"count": 1}, "$setOnInsert": {"expires_at": expires_at}},
                upsert=True,
                return_document=ReturnDocument.AFTER,
            )
        except DuplicateKeyError:
            db.rate_limits.update_one({"_id": key}, {"$inc": {"count": 1}})
            document = db.rate_limits.find_one({"_id": key}, {"count": 1})
        return int((document or {}).get("count", 0))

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

        now = time.time()
        bucket = math.floor(now / window)
        ip = self._client_ip(request)
        digest = hashlib.sha256(f"{settings.jwt_secret}:{ip}:{rule_index}:{bucket}".encode()).hexdigest()
        bucket_ends_at = (bucket + 1) * window
        expires_at = datetime.fromtimestamp(bucket_ends_at + 60, tz=timezone.utc)
        count = await asyncio.to_thread(self._increment, digest, expires_at)
        if count > limit:
            retry_after = max(1, math.ceil(bucket_ends_at - now))
            return JSONResponse(
                status_code=429,
                content={"detail": {"code": "RATE_LIMITED", "message": "Too many requests. Please wait a moment and try again.", "fields": {}}},
                headers={"Retry-After": str(retry_after)},
            )
        return await call_next(request)
