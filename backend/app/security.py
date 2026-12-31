import base64
import hashlib
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt
from bson import ObjectId
from fastapi import Request, Response

from .config import settings
from .db import db
from .utils import api_error, utcnow

ACCESS_COOKIE = "fx_access"
REFRESH_COOKIE = "fx_refresh"
PASSWORD_MIN = 10
PASSWORD_MAX = 128
# Two tabs (or a retried request) can present the same refresh token at once.
# The token that wins rotation is revoked, so the loser gets a short reuse window
# instead of being signed out.
REFRESH_REUSE_GRACE = timedelta(seconds=30)


def _prehash(password: str) -> bytes:
    return base64.b64encode(hashlib.sha256(password.encode("utf-8")).digest())


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_prehash(password), bcrypt.gensalt(rounds=12)).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(_prehash(password), password_hash.encode("ascii"))
    except (ValueError, TypeError):
        return False


def validate_password(password: str, field: str = "password") -> None:
    if not isinstance(password, str) or len(password) < PASSWORD_MIN:
        api_error(422, "WEAK_PASSWORD", f"Use a password with at least {PASSWORD_MIN} characters.", {field: f"Use at least {PASSWORD_MIN} characters"})
    if len(password) > PASSWORD_MAX:
        api_error(422, "WEAK_PASSWORD", "Choose a shorter password.", {field: f"Use at most {PASSWORD_MAX} characters"})
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        api_error(422, "WEAK_PASSWORD", "Include letters and numbers in your password.", {field: "Include letters and numbers"})


def create_access_token(user: dict[str, Any]) -> str:
    now = utcnow()
    payload = {
        "sub": str(user["_id"]),
        "role": user.get("role", "user"),
        "typ": "access",
        "gen": int(user.get("token_gen", 0)),
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.access_token_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def decode_access_token(token: str) -> dict[str, Any] | None:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
        if payload.get("typ") != "access" or not payload.get("sub"):
            return None
        return payload
    except jwt.PyJWTError:
        return None


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _cookie_secure(request: Request) -> bool:
    mode = settings.cookie_secure
    if mode in {"true", "1", "yes"}:
        return True
    if mode in {"false", "0", "no"}:
        return False
    proto = request.headers.get("x-forwarded-proto", request.url.scheme or "http")
    return proto.split(",")[0].strip().lower() == "https"


def _cookie_attrs(request: Request) -> tuple[bool, str]:
    # Previews embed the app in a cross-site iframe, where SameSite=Lax cookies
    # are never sent on API requests. SameSite=None keeps the session alive in
    # embedded contexts and still requires Secure, so only use it over HTTPS.
    secure = _cookie_secure(request)
    mode = settings.cookie_samesite
    if mode == "none":
        return True, "none"
    if mode == "lax":
        return secure, "lax"
    return (secure, "none") if secure else (False, "lax")


def _set_cookie(response: Response, request: Request, key: str, value: str, max_age: int) -> None:
    secure, samesite = _cookie_attrs(request)
    response.set_cookie(
        key=key,
        value=value,
        max_age=max_age,
        httponly=True,
        secure=secure,
        samesite=samesite,
        path="/",
    )


def issue_session(user: dict[str, Any], request: Request, response: Response, remember: bool = False) -> dict[str, Any]:
    access = create_access_token(user)
    days = settings.refresh_token_remember_days if remember else settings.refresh_token_days
    raw_refresh = secrets.token_urlsafe(48)
    now = utcnow()
    db.refresh_tokens.insert_one(
        {
            "token_hash": _hash_token(raw_refresh),
            "jti": uuid.uuid4().hex,
            "user_id": user["_id"],
            "remember": bool(remember),
            "revoked": False,
            "revoked_at": None,
            "revoked_reason": None,
            "created_at": now,
            "expires_at": now + timedelta(days=days),
            "ip": (request.headers.get("x-forwarded-for", request.client.host if request.client else "") or "").split(",")[0].strip(),
            "user_agent": (request.headers.get("user-agent") or "")[:300],
        }
    )
    _set_cookie(response, request, ACCESS_COOKIE, access, settings.access_token_minutes * 60)
    _set_cookie(response, request, REFRESH_COOKIE, raw_refresh, days * 86400)
    db.users.update_one({"_id": user["_id"]}, {"$set": {"last_login_at": now, "updated_at": now}})
    return {"access_token": access, "token_type": "bearer", "expires_in": settings.access_token_minutes * 60}


def rotate_session(request: Request, response: Response) -> dict[str, Any]:
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        api_error(401, "REFRESH_REQUIRED", "Your session has expired. Please sign in again.")
    token_hash = _hash_token(raw)
    now = utcnow()
    token_doc = db.refresh_tokens.find_one_and_update(
        {"token_hash": token_hash, "revoked": False, "expires_at": {"$gt": now}},
        {"$set": {"revoked": True, "revoked_at": now, "revoked_reason": "rotated"}},
    )
    if not token_doc:
        # Only tokens revoked by rotation (never logout/password reset) qualify
        # for the reuse window. Cookies are intentionally left untouched: a
        # late/duplicate request must not wipe the browser's live session.
        token_doc = db.refresh_tokens.find_one(
            {
                "token_hash": token_hash,
                "revoked_reason": "rotated",
                "revoked_at": {"$gt": now - REFRESH_REUSE_GRACE},
                "expires_at": {"$gt": now},
            }
        )
    if not token_doc:
        api_error(401, "INVALID_REFRESH", "Your session has expired. Please sign in again.")
    user = db.users.find_one({"_id": token_doc["user_id"]})
    if not user or user.get("status") != "active":
        clear_session_cookies(response, request)
        api_error(401, "ACCOUNT_UNAVAILABLE", "This account is not available. Please contact support.")
    return issue_session(user, request, response, bool(token_doc.get("remember")))


def revoke_refresh_token(raw: str | None) -> None:
    if not raw:
        return
    now = utcnow()
    db.refresh_tokens.update_one(
        {"token_hash": _hash_token(raw), "revoked": False},
        {"$set": {"revoked": True, "revoked_at": now, "revoked_reason": "logout"}},
    )


def revoke_all_sessions(user_id: ObjectId) -> None:
    now = utcnow()
    db.refresh_tokens.update_many(
        {"user_id": user_id, "revoked": False},
        {"$set": {"revoked": True, "revoked_at": now, "revoked_reason": "sessions_revoked"}},
    )
    db.users.update_one({"_id": user_id}, {"$inc": {"token_gen": 1}})


def clear_session_cookies(response: Response, request: Request | None = None) -> None:
    if request is not None:
        secure, samesite = _cookie_attrs(request)
    else:
        secure, samesite = False, "lax"
    for key in (ACCESS_COOKIE, REFRESH_COOKIE):
        response.delete_cookie(key, path="/", secure=secure, httponly=True, samesite=samesite)


def create_email_token(user_id: ObjectId, kind: str, minutes: int) -> str:
    raw = secrets.token_urlsafe(32)
    now = utcnow()
    db.email_tokens.update_many({"user_id": user_id, "kind": kind, "used_at": None}, {"$set": {"used_at": now}})
    db.email_tokens.insert_one(
        {
            "token_hash": _hash_token(raw),
            "user_id": user_id,
            "kind": kind,
            "used_at": None,
            "created_at": now,
            "expires_at": now + timedelta(minutes=minutes),
        }
    )
    return raw


def consume_email_token(raw: str, kind: str) -> dict[str, Any] | None:
    if not raw:
        return None
    now = utcnow()
    return db.email_tokens.find_one_and_update(
        {"token_hash": _hash_token(raw), "kind": kind, "used_at": None, "expires_at": {"$gt": now}},
        {"$set": {"used_at": now}},
    )


def _token_from_request(request: Request) -> str | None:
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip() or None
    return request.cookies.get(ACCESS_COOKIE)


def get_current_user(request: Request) -> dict[str, Any]:
    token = _token_from_request(request)
    if not token:
        api_error(401, "NOT_AUTHENTICATED", "Please sign in to continue.")
    payload = decode_access_token(token)
    if not payload:
        api_error(401, "INVALID_TOKEN", "Your session is no longer valid. Please sign in again.")
    try:
        user_id = ObjectId(payload["sub"])
    except Exception:
        api_error(401, "INVALID_TOKEN", "Your session is no longer valid. Please sign in again.")
    user = db.users.find_one({"_id": user_id})
    if not user:
        api_error(401, "INVALID_TOKEN", "Your session is no longer valid. Please sign in again.")
    if user.get("status") != "active":
        api_error(403, "ACCOUNT_SUSPENDED", "This account has been suspended. Please contact support.")
    if int(payload.get("gen", 0)) != int(user.get("token_gen", 0)):
        api_error(401, "INVALID_TOKEN", "Your session is no longer valid. Please sign in again.")
    return user


def access_expires_in(request: Request) -> int | None:
    token = _token_from_request(request)
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload or "exp" not in payload:
        return None
    return max(0, int(payload["exp"] - utcnow().timestamp()))


def optional_user(request: Request) -> dict[str, Any] | None:
    token = _token_from_request(request)
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload:
        return None
    try:
        user = db.users.find_one({"_id": ObjectId(payload["sub"])})
    except Exception:
        return None
    if not user or user.get("status") != "active":
        return None
    return user


def require_verified(request: Request) -> dict[str, Any]:
    user = get_current_user(request)
    if not user.get("is_verified"):
        api_error(403, "EMAIL_NOT_VERIFIED", "Verify your email address to access this feature.")
    return user


ROLE_OWNER = "owner"
ROLE_ADMIN = "admin"
ADMIN_ROLES = (ROLE_ADMIN, ROLE_OWNER)


def is_admin(user: dict[str, Any] | None) -> bool:
    return bool(user) and user.get("role") in ADMIN_ROLES


def is_owner(user: dict[str, Any] | None) -> bool:
    return bool(user) and user.get("role") == ROLE_OWNER


def require_admin(request: Request) -> dict[str, Any]:
    user = get_current_user(request)
    if not is_admin(user):
        api_error(403, "ADMIN_REQUIRED", "Administrator access is required.")
    return user


def require_owner(request: Request) -> dict[str, Any]:
    user = get_current_user(request)
    if not is_owner(user):
        api_error(403, "OWNER_REQUIRED", "Only the FundX Network owner can perform this action.")
    return user


def user_public(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(user["_id"]),
        "full_name": user.get("full_name", ""),
        "email": user.get("email", ""),
        "discord_username": user.get("discord_username", ""),
        "role": user.get("role", "user"),
        "is_verified": bool(user.get("is_verified")),
        "status": user.get("status", "active"),
        "created_at": user.get("created_at"),
        "last_login_at": user.get("last_login_at"),
    }


def normalize_email(value: Any) -> str:
    return str(value or "").strip().lower()
