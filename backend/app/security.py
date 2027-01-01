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

# The Admin Panel and the Client Area are separate identity spaces. Each realm
# has its own account documents (the same email may exist in both), its own
# cookies, its own tokens and its own session records, so signing in to one
# area never grants, replaces or leaks access to the other.
REALM_CLIENT = "client"
REALM_ADMIN = "admin"
REALMS = (REALM_CLIENT, REALM_ADMIN)

COOKIE_NAMES: dict[str, tuple[str, str]] = {
    REALM_CLIENT: ("fx_client_access", "fx_client_refresh"),
    REALM_ADMIN: ("fx_admin_access", "fx_admin_refresh"),
}
CHALLENGE_COOKIES: dict[str, str] = {
    REALM_CLIENT: "fx_client_2fa",
    REALM_ADMIN: "fx_admin_2fa",
}
LEGACY_COOKIES = ("fx_access", "fx_refresh")

PASSWORD_MIN = 10
PASSWORD_MAX = 128
# Two tabs (or a retried request) can present the same refresh token at once.
# The token that wins rotation is revoked, so the loser gets a short reuse window
# instead of being signed out.
REFRESH_REUSE_GRACE = timedelta(seconds=30)
CHALLENGE_MINUTES = 10

ROLE_OWNER = "owner"
ROLE_ADMIN = "admin"
ROLE_CLIENT = "user"
ADMIN_ROLES = (ROLE_ADMIN, ROLE_OWNER)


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


def normalize_area(value: Any) -> str:
    raw = str(value or "").strip().lower()
    if raw in ("admin", "admin-panel", "admin_panel", "panel", "staff"):
        return REALM_ADMIN
    if raw in ("", "client", "client-area", "client_area", "user", "member", "customer"):
        return REALM_CLIENT
    api_error(422, "INVALID_AREA", "Choose a valid sign-in area.", {"area": "Use client or admin"})


def realm_of(user: dict[str, Any] | None) -> str:
    if not user:
        return REALM_CLIENT
    realm = user.get("realm")
    if realm in REALMS:
        return realm
    return REALM_ADMIN if user.get("role") in ADMIN_ROLES else REALM_CLIENT


def is_admin(user: dict[str, Any] | None) -> bool:
    return bool(user) and realm_of(user) == REALM_ADMIN and user.get("role") in ADMIN_ROLES


def is_owner(user: dict[str, Any] | None) -> bool:
    return (
        bool(user)
        and realm_of(user) == REALM_ADMIN
        and user.get("role") == ROLE_OWNER
        and normalize_email(user.get("email")) == settings.admin_email
    )


# ------------------------------------------------------------------ tokens


def create_access_token(user: dict[str, Any], realm: str, sid: str | None = None) -> str:
    now = utcnow()
    payload = {
        "sub": str(user["_id"]),
        "realm": realm,
        "sid": sid or "",
        "role": user.get("role", ROLE_CLIENT),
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
        if payload.get("realm") not in REALMS:
            return None
        return payload
    except jwt.PyJWTError:
        return None


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ cookies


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


def _delete_cookie(response: Response, request: Request, key: str) -> None:
    secure, samesite = _cookie_attrs(request)
    response.delete_cookie(key, path="/", secure=secure, httponly=True, samesite=samesite)


def _client_ip(request: Request) -> str:
    raw = request.headers.get("x-real-ip", "") or (request.client.host if request.client else "")
    return raw.strip()[:100]


def _user_agent(request: Request) -> str:
    return (request.headers.get("user-agent") or "")[:300]


def device_label(user_agent: str | None) -> str:
    ua = str(user_agent or "")
    browser = "Unknown browser"
    for needle, label in (
        ("Edg/", "Edge"),
        ("OPR/", "Opera"),
        ("Chrome/", "Chrome"),
        ("Firefox/", "Firefox"),
        ("Safari/", "Safari"),
        ("curl/", "curl"),
        ("python", "Python client"),
    ):
        if needle.lower() in ua.lower():
            browser = label
            break
    system = "Unknown device"
    for needle, label in (
        ("iPhone", "iPhone"),
        ("iPad", "iPad"),
        ("Android", "Android"),
        ("Windows", "Windows"),
        ("Mac OS X", "macOS"),
        ("Macintosh", "macOS"),
        ("Linux", "Linux"),
    ):
        if needle in ua:
            system = label
            break
    if browser == "Unknown browser" and system == "Unknown device":
        return "Unknown device"
    return f"{browser} on {system}"


# ------------------------------------------------------------------ sessions


def issue_session(
    user: dict[str, Any],
    request: Request,
    response: Response,
    remember: bool = False,
    realm: str = REALM_CLIENT,
    session_id: str | None = None,
    session_started_at: datetime | None = None,
    is_login: bool = True,
) -> dict[str, Any]:
    realm = realm if realm in REALMS else realm_of(user)
    access_cookie, refresh_cookie = COOKIE_NAMES[realm]
    days = settings.refresh_token_remember_days if remember else settings.refresh_token_days
    raw_refresh = secrets.token_urlsafe(48)
    now = utcnow()
    sid = session_id or uuid.uuid4().hex
    db.refresh_tokens.insert_one(
        {
            "token_hash": _hash_token(raw_refresh),
            "jti": uuid.uuid4().hex,
            "session_id": sid,
            "user_id": user["_id"],
            "realm": realm,
            "remember": bool(remember),
            "revoked": False,
            "revoked_at": None,
            "revoked_reason": None,
            "created_at": now,
            "session_started_at": session_started_at or now,
            "last_used_at": now,
            "expires_at": now + timedelta(days=days),
            "ip": _client_ip(request),
            "user_agent": _user_agent(request),
        }
    )
    access = create_access_token(user, realm, sid=sid)
    _set_cookie(response, request, access_cookie, access, settings.access_token_minutes * 60)
    _set_cookie(response, request, refresh_cookie, raw_refresh, days * 86400)
    if is_login:
        db.users.update_one({"_id": user["_id"]}, {"$set": {"last_login_at": now, "updated_at": now}})
    return {
        "access_token": access,
        "token_type": "bearer",
        "expires_in": settings.access_token_minutes * 60,
        "realm": realm,
    }


def rotate_session(request: Request, response: Response, realm: str = REALM_CLIENT) -> dict[str, Any]:
    realm = normalize_area(realm)
    _, refresh_cookie = COOKIE_NAMES[realm]
    raw = request.cookies.get(refresh_cookie)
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
    if not token_doc or token_doc.get("realm", REALM_CLIENT) != realm:
        api_error(401, "INVALID_REFRESH", "Your session has expired. Please sign in again.")
    user = db.users.find_one({"_id": token_doc["user_id"], "realm": realm})
    if not user or user.get("status") != "active":
        clear_session_cookies(response, request, realm)
        api_error(401, "ACCOUNT_UNAVAILABLE", "This account is not available. Please contact support.")
    return issue_session(
        user,
        request,
        response,
        bool(token_doc.get("remember")),
        realm=realm,
        session_id=token_doc.get("session_id"),
        session_started_at=token_doc.get("session_started_at"),
        is_login=False,
    )


def revoke_refresh_token(raw: str | None, reason: str = "logout") -> None:
    if not raw:
        return
    now = utcnow()
    db.refresh_tokens.update_one(
        {"token_hash": _hash_token(raw), "revoked": False},
        {"$set": {"revoked": True, "revoked_at": now, "revoked_reason": reason}},
    )


def revoke_session(user_id: ObjectId, session_id: str, reason: str = "session_revoked") -> int:
    now = utcnow()
    result = db.refresh_tokens.update_many(
        {"user_id": user_id, "session_id": session_id, "revoked": False},
        {"$set": {"revoked": True, "revoked_at": now, "revoked_reason": reason}},
    )
    return int(result.modified_count)


def revoke_all_sessions(user_id: ObjectId) -> None:
    now = utcnow()
    db.refresh_tokens.update_many(
        {"user_id": user_id, "revoked": False},
        {"$set": {"revoked": True, "revoked_at": now, "revoked_reason": "sessions_revoked"}},
    )
    db.users.update_one({"_id": user_id}, {"$inc": {"token_gen": 1}})


def clear_session_cookies(response: Response, request: Request | None = None, realm: str | None = None) -> None:
    if request is not None:
        for key in (COOKIE_NAMES[realm] if realm in REALMS else ()):
            _delete_cookie(response, request, key)
        if realm is None:
            for names in COOKIE_NAMES.values():
                for key in names:
                    _delete_cookie(response, request, key)
            for key in LEGACY_COOKIES:
                _delete_cookie(response, request, key)
    else:
        for names in COOKIE_NAMES.values():
            for key in names:
                response.delete_cookie(key, path="/")
        for key in LEGACY_COOKIES:
            response.delete_cookie(key, path="/")


# ------------------------------------------------------- two-factor challenge


def create_2fa_challenge(user: dict[str, Any], request: Request, response: Response, remember: bool, realm: str) -> str:
    raw = secrets.token_urlsafe(32)
    now = utcnow()
    db.two_factor_challenges.delete_many({"user_id": user["_id"], "used": False})
    db.two_factor_challenges.insert_one(
        {
            "token_hash": _hash_token(raw),
            "user_id": user["_id"],
            "realm": realm,
            "remember": bool(remember),
            "attempts": 0,
            "used": False,
            "created_at": now,
            "expires_at": now + timedelta(minutes=CHALLENGE_MINUTES),
            "ip": _client_ip(request),
            "user_agent": _user_agent(request),
        }
    )
    _set_cookie(response, request, CHALLENGE_COOKIES[realm], raw, CHALLENGE_MINUTES * 60)
    return raw


def clear_2fa_challenge_cookie(response: Response, request: Request, realm: str) -> None:
    _delete_cookie(response, request, CHALLENGE_COOKIES[realm])


def find_2fa_challenge(raw: str | None, realm: str) -> dict[str, Any] | None:
    if not raw:
        return None
    return db.two_factor_challenges.find_one(
        {"token_hash": _hash_token(raw), "used": False, "realm": realm, "expires_at": {"$gt": utcnow()}}
    )


# ------------------------------------------------------------------ email tokens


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


def find_used_email_token(raw: str, kind: str) -> dict[str, Any] | None:
    if not raw:
        return None
    return db.email_tokens.find_one(
        {
            "token_hash": _hash_token(raw),
            "kind": kind,
            "used_at": {"$exists": True, "$ne": None},
            "expires_at": {"$gt": utcnow()},
        }
    )


# ------------------------------------------------------------------ request auth


def _token_from_request(request: Request, realm: str) -> str | None:
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip() or None
    return request.cookies.get(COOKIE_NAMES[realm][0])


def _resolve_token_user(request: Request, realm: str) -> tuple[dict[str, Any] | None, str | None]:
    """Return (user, error_code). error_code is None when the user is valid."""
    token = _token_from_request(request, realm)
    if not token:
        return None, "NOT_AUTHENTICATED"
    payload = decode_access_token(token)
    if not payload or payload.get("realm") != realm:
        return None, "INVALID_TOKEN"
    try:
        user_id = ObjectId(payload["sub"])
    except Exception:
        return None, "INVALID_TOKEN"
    user = db.users.find_one({"_id": user_id})
    if not user or realm_of(user) != realm:
        return None, "INVALID_TOKEN"
    if user.get("status") != "active":
        return user, "ACCOUNT_SUSPENDED"
    if int(payload.get("gen", 0)) != int(user.get("token_gen", 0)):
        return None, "INVALID_TOKEN"
    return user, None


def get_current_user(request: Request, realm: str = REALM_CLIENT) -> dict[str, Any]:
    realm = normalize_area(realm)
    user, error = _resolve_token_user(request, realm)
    if error == "NOT_AUTHENTICATED":
        api_error(401, "NOT_AUTHENTICATED", "Please sign in to continue.")
    if error == "ACCOUNT_SUSPENDED":
        api_error(403, "ACCOUNT_SUSPENDED", "This account has been suspended. Please contact support.")
    if error or not user:
        api_error(401, "INVALID_TOKEN", "Your session is no longer valid. Please sign in again.")
    return user


def try_get_current_user(request: Request, realm: str = REALM_CLIENT) -> dict[str, Any] | None:
    user, error = _resolve_token_user(request, realm)
    if error or not user:
        return None
    return user


def access_expires_in(request: Request, realm: str = REALM_CLIENT) -> int | None:
    token = _token_from_request(request, normalize_area(realm))
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload or "exp" not in payload:
        return None
    return max(0, int(payload["exp"] - utcnow().timestamp()))


def optional_user(request: Request, realm: str = REALM_CLIENT) -> dict[str, Any] | None:
    return try_get_current_user(request, realm)


def current_session_id(request: Request, realm: str = REALM_CLIENT) -> str | None:
    token = _token_from_request(request, normalize_area(realm))
    if not token:
        return None
    payload = decode_access_token(token)
    return (payload or {}).get("sid") or None


def require_verified(request: Request, realm: str = REALM_CLIENT) -> dict[str, Any]:
    user = get_current_user(request, realm)
    if not user.get("is_verified"):
        api_error(403, "EMAIL_NOT_VERIFIED", "Verify your email address to access this feature.")
    return user


def require_admin(request: Request) -> dict[str, Any]:
    user = try_get_current_user(request, REALM_ADMIN)
    if user and is_admin(user):
        return user
    # A client-area session is never an admin session.
    if optional_user(request, REALM_CLIENT):
        api_error(403, "ADMIN_REQUIRED", "Administrator access is required.")
    if _token_from_request(request, REALM_ADMIN):
        api_error(401, "INVALID_TOKEN", "Your admin session is no longer valid. Please sign in again.")
    api_error(401, "NOT_AUTHENTICATED", "Please sign in to the Admin Panel to continue.")


def require_owner(request: Request) -> dict[str, Any]:
    user = require_admin(request)
    if not is_owner(user):
        api_error(403, "OWNER_REQUIRED", "Only the FundX Network owner can perform this action.")
    return user


# ------------------------------------------------------------------ login activity


def record_login_activity(
    user: dict[str, Any] | None,
    realm: str,
    request: Request,
    *,
    event: str = "login",
    method: str = "password",
    success: bool = True,
    reason: str | None = None,
) -> None:
    if not user:
        return
    db.login_history.insert_one(
        {
            "user_id": user["_id"],
            "realm": realm,
            "event": event,
            "method": method,
            "success": bool(success),
            "reason": reason,
            "ip": _client_ip(request),
            "user_agent": _user_agent(request),
            "created_at": utcnow(),
        }
    )


# ------------------------------------------------------------------ serialization


def user_public(user: dict[str, Any]) -> dict[str, Any]:
    realm = realm_of(user)
    role = user.get("role", ROLE_CLIENT)
    if realm == REALM_ADMIN and role == ROLE_OWNER and not is_owner(user):
        role = ROLE_ADMIN
    two_factor = user.get("two_factor") or {}
    enabled = bool(two_factor.get("enabled"))
    prompt = realm == REALM_CLIENT and not enabled and not two_factor.get("prompt_dismissed_at")
    return {
        "id": str(user["_id"]),
        "full_name": user.get("full_name", ""),
        "email": user.get("email", ""),
        "discord_username": user.get("discord_username", ""),
        "role": role,
        "realm": realm,
        "is_verified": bool(user.get("is_verified")),
        "status": user.get("status", "active"),
        "created_at": user.get("created_at"),
        "last_login_at": user.get("last_login_at"),
        "two_factor_enabled": enabled,
        "two_factor_prompt": prompt,
        "recovery_codes_remaining": len(two_factor.get("recovery_code_hashes") or []),
    }


def normalize_email(value: Any) -> str:
    return str(value or "").strip().lower()
