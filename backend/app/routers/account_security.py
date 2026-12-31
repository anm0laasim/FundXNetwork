import hmac
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from ..config import settings
from ..db import db
from ..email_service import add_in_app, send_email
from ..security import (
    CHALLENGE_COOKIES,
    clear_2fa_challenge_cookie,
    clear_session_cookies,
    current_session_id,
    device_label,
    find_2fa_challenge,
    get_current_user,
    issue_session,
    normalize_area,
    record_login_activity,
    revoke_all_sessions,
    revoke_session,
    user_public,
    verify_password,
)
from ..services import frontend_link
from ..two_factor import (
    decrypt_secret,
    encrypt_secret,
    generate_recovery_codes,
    generate_totp_secret,
    hash_recovery_code,
    match_totp,
    otpauth_uri,
    qr_data_uri,
)
from ..utils import api_error, utcnow

router = APIRouter(prefix="/auth", tags=["account-security"])

SETUP_TTL_MINUTES = 10
CHALLENGE_MAX_ATTEMPTS = 5


def _account(request: Request, area: str | None) -> tuple[str, dict[str, Any]]:
    realm = normalize_area(area)
    return realm, get_current_user(request, realm)


class AreaIn(BaseModel):
    area: str | None = Field(default=None, max_length=20)


class CodeIn(AreaIn):
    code: str = Field(min_length=4, max_length=32)


class SensitiveIn(CodeIn):
    password: str = Field(min_length=1, max_length=200)


class VerifyTwoFactorIn(AreaIn):
    code: str = Field(min_length=4, max_length=32)
    challenge_token: str | None = Field(default=None, max_length=200)


def _format_manual_key(secret: str) -> str:
    return " ".join(secret[i : i + 4] for i in range(0, len(secret), 4))


def _notify(user: dict[str, Any], title: str, body: str) -> None:
    add_in_app(user["_id"], "security", title, body, frontend_link("client-settings") if user.get("realm") != "admin" else None)
    send_email(
        user["email"],
        f"FundX Network security alert: {title}",
        "account_security",
        title,
        body,
        details=[("Account", user["email"]), ("Area", "Admin Panel" if user.get("realm") == "admin" else "Client Area")],
        footnote="If you did not make this change, reset your password and contact support immediately.",
        user_id=user["_id"],
    )


def _verify_second_factor(user: dict[str, Any], code: str, allow_recovery: bool = True) -> str:
    """Verify a TOTP or recovery code for an already signed-in account. Returns the method used."""
    tf = dict(user.get("two_factor") or {})
    secret = decrypt_secret(tf.get("secret_enc"))
    if not tf.get("enabled") or not secret:
        api_error(409, "TWO_FACTOR_NOT_ENABLED", "Two-factor authentication is not enabled on this account.")
    if match_totp(secret, code) is not None:
        return "authenticator"
    if allow_recovery:
        hashes = list(tf.get("recovery_code_hashes") or [])
        candidate = hash_recovery_code(code)
        for stored in hashes:
            if hmac.compare_digest(str(stored), candidate):
                hashes.remove(stored)
                tf["recovery_code_hashes"] = hashes
                db.users.update_one({"_id": user["_id"]}, {"$set": {"two_factor": tf, "updated_at": utcnow()}})
                return "recovery_code"
    api_error(400, "INVALID_CODE", "That verification code isn't valid.", {"code": "Invalid verification code"})
    return ""


def _verify_password_or_error(user: dict[str, Any], password: str) -> None:
    if not verify_password(password, user.get("password_hash", "")):
        api_error(400, "INVALID_PASSWORD", "Your password is incorrect.", {"password": "Incorrect password"})


# ------------------------------------------------------------------ setup


@router.get("/2fa/status")
def two_factor_status(request: Request, area: str | None = None) -> dict[str, Any]:
    realm, user = _account(request, area)
    tf = user.get("two_factor") or {}
    enabled = bool(tf.get("enabled"))
    pending_expires = tf.get("pending_expires_at")
    pending = bool(not enabled and tf.get("pending_secret_enc") and pending_expires and pending_expires > utcnow())
    return {
        "enabled": enabled,
        "enabled_at": tf.get("enabled_at") if enabled else None,
        "recovery_codes_remaining": len(tf.get("recovery_code_hashes") or []) if enabled else 0,
        "pending": pending,
        "realm": realm,
    }


@router.post("/2fa/setup")
def two_factor_setup(request: Request, payload: AreaIn | None = None) -> dict[str, Any]:
    realm, user = _account(request, payload.area if payload else None)
    tf = dict(user.get("two_factor") or {})
    if tf.get("enabled"):
        api_error(409, "TWO_FACTOR_ALREADY_ENABLED", "Two-factor authentication is already enabled on this account.")
    now = utcnow()
    secret = generate_totp_secret()
    tf["pending_secret_enc"] = encrypt_secret(secret)
    tf["pending_expires_at"] = now + timedelta(minutes=SETUP_TTL_MINUTES)
    db.users.update_one({"_id": user["_id"]}, {"$set": {"two_factor": tf, "updated_at": now}})
    uri = otpauth_uri(secret, user["email"], settings.totp_issuer)
    return {
        "message": "Scan the QR code or enter the setup key in your authenticator app, then verify the 6-digit code.",
        "secret": _format_manual_key(secret),
        "otpauth_uri": uri,
        "qr": qr_data_uri(uri),
        "issuer": settings.totp_issuer,
        "account": user["email"],
        "expires_in": SETUP_TTL_MINUTES * 60,
        "realm": realm,
    }


@router.post("/2fa/enable")
def two_factor_enable(payload: CodeIn, request: Request) -> dict[str, Any]:
    realm, user = _account(request, payload.area)
    tf = dict(user.get("two_factor") or {})
    if tf.get("enabled"):
        api_error(409, "TWO_FACTOR_ALREADY_ENABLED", "Two-factor authentication is already enabled on this account.")
    pending_enc = tf.get("pending_secret_enc")
    pending_expires = tf.get("pending_expires_at")
    secret = decrypt_secret(pending_enc)
    if not secret or not pending_expires or pending_expires <= utcnow():
        api_error(400, "SETUP_EXPIRED", "Your two-factor setup session has expired. Start the setup again.")
    if match_totp(secret, payload.code) is None:
        api_error(
            400,
            "INVALID_CODE",
            "That code isn't valid. Enter the newest 6-digit code from your authenticator app.",
            {"code": "Invalid verification code"},
        )
    now = utcnow()
    codes = generate_recovery_codes()
    new_tf = {
        "enabled": True,
        "secret_enc": pending_enc,
        "enabled_at": now,
        "last_used_step": None,
        "recovery_code_hashes": [hash_recovery_code(code) for code in codes],
        "prompt_dismissed_at": tf.get("prompt_dismissed_at"),
    }
    db.users.update_one({"_id": user["_id"]}, {"$set": {"two_factor": new_tf, "updated_at": now}})
    _notify(
        user,
        "Two-factor authentication enabled",
        "Two-factor authentication was enabled on your account. Keep your recovery codes somewhere safe — they are shown only once.",
    )
    return {
        "message": "Two-factor authentication is now enabled.",
        "enabled": True,
        "enabled_at": now,
        "recovery_codes": codes,
        "recovery_codes_remaining": len(codes),
        "realm": realm,
    }


@router.post("/2fa/disable")
def two_factor_disable(payload: SensitiveIn, request: Request) -> dict[str, Any]:
    realm, user = _account(request, payload.area)
    tf = dict(user.get("two_factor") or {})
    if not tf.get("enabled"):
        api_error(409, "TWO_FACTOR_NOT_ENABLED", "Two-factor authentication is not enabled on this account.")
    _verify_password_or_error(user, payload.password)
    method = _verify_second_factor(user, payload.code, allow_recovery=True)
    now = utcnow()
    db.users.update_one(
        {"_id": user["_id"]},
        {
            "$set": {
                "two_factor": {"enabled": False, "disabled_at": now, "prompt_dismissed_at": now},
                "updated_at": now,
            }
        },
    )
    _notify(
        user,
        "Two-factor authentication disabled",
        f"Two-factor authentication was turned off using your password and a {('recovery code' if method == 'recovery_code' else 'authenticator code')}. If this wasn't you, contact support immediately.",
    )
    return {"message": "Two-factor authentication has been disabled.", "enabled": False, "realm": realm}


@router.post("/2fa/recovery-codes/regenerate")
def two_factor_regenerate_recovery_codes(payload: SensitiveIn, request: Request) -> dict[str, Any]:
    realm, user = _account(request, payload.area)
    tf = dict(user.get("two_factor") or {})
    if not tf.get("enabled"):
        api_error(409, "TWO_FACTOR_NOT_ENABLED", "Two-factor authentication is not enabled on this account.")
    _verify_password_or_error(user, payload.password)
    _verify_second_factor(user, payload.code, allow_recovery=False)
    codes = generate_recovery_codes()
    tf = dict(user.get("two_factor") or {})
    tf["recovery_code_hashes"] = [hash_recovery_code(code) for code in codes]
    db.users.update_one({"_id": user["_id"]}, {"$set": {"two_factor": tf, "updated_at": utcnow()}})
    _notify(
        user,
        "Recovery codes regenerated",
        "New two-factor recovery codes were generated. Your previous recovery codes no longer work.",
    )
    return {
        "message": "New recovery codes generated. Your previous recovery codes no longer work.",
        "recovery_codes": codes,
        "recovery_codes_remaining": len(codes),
        "realm": realm,
    }


@router.post("/2fa/prompt-dismiss")
def two_factor_prompt_dismiss(request: Request, payload: AreaIn | None = None) -> dict[str, Any]:
    realm, user = _account(request, payload.area if payload else None)
    tf = dict(user.get("two_factor") or {})
    if tf.get("enabled"):
        return {"message": "Two-factor authentication is already enabled.", "enabled": True}
    tf["prompt_dismissed_at"] = utcnow()
    db.users.update_one({"_id": user["_id"]}, {"$set": {"two_factor": tf, "updated_at": utcnow()}})
    return {"message": "You can enable two-factor authentication any time from Security Settings.", "enabled": False, "realm": realm}


# ------------------------------------------------------------------ sign-in challenge


@router.post("/2fa/verify")
def two_factor_verify(payload: VerifyTwoFactorIn, request: Request, response: Response) -> dict[str, Any]:
    realm = normalize_area(payload.area)
    raw = payload.challenge_token or request.cookies.get(CHALLENGE_COOKIES[realm])
    challenge = find_2fa_challenge(raw, realm)
    if not challenge:
        api_error(401, "CHALLENGE_EXPIRED", "Your verification session has expired. Please sign in again.")

    if int(challenge.get("attempts", 0)) >= CHALLENGE_MAX_ATTEMPTS:
        db.two_factor_challenges.update_one({"_id": challenge["_id"]}, {"$set": {"used": True, "used_at": utcnow()}})
        clear_2fa_challenge_cookie(response, request, realm)
        api_error(429, "TOO_MANY_ATTEMPTS", "Too many incorrect codes. Please sign in again.")

    user = db.users.find_one({"_id": challenge["user_id"], "realm": realm})
    if not user or user.get("status") != "active":
        api_error(401, "ACCOUNT_UNAVAILABLE", "This account is not available. Please contact support.")

    tf = dict(user.get("two_factor") or {})
    secret = decrypt_secret(tf.get("secret_enc"))
    method = "password"
    if tf.get("enabled") and secret:
        step = match_totp(secret, payload.code, tf.get("last_used_step"))
        if step is not None:
            tf["last_used_step"] = step
            db.users.update_one({"_id": user["_id"]}, {"$set": {"two_factor": tf, "updated_at": utcnow()}})
            method = "authenticator"
        else:
            hashes = list(tf.get("recovery_code_hashes") or [])
            candidate = hash_recovery_code(payload.code)
            matched = next((h for h in hashes if hmac.compare_digest(str(h), candidate)), None)
            if matched is None:
                db.two_factor_challenges.update_one({"_id": challenge["_id"]}, {"$inc": {"attempts": 1}})
                record_login_activity(user, realm, request, success=False, method="two_factor", reason="invalid_code")
                api_error(
                    400,
                    "INVALID_CODE",
                    "That code isn't valid. Check your authenticator app and try again, or use a recovery code.",
                    {"code": "Invalid code"},
                )
            hashes.remove(matched)
            tf["recovery_code_hashes"] = hashes
            db.users.update_one({"_id": user["_id"]}, {"$set": {"two_factor": tf, "updated_at": utcnow()}})
            method = "recovery_code"

    db.two_factor_challenges.update_one({"_id": challenge["_id"]}, {"$set": {"used": True, "used_at": utcnow()}})
    clear_2fa_challenge_cookie(response, request, realm)
    session = issue_session(user, request, response, bool(challenge.get("remember")), realm=realm)
    record_login_activity(user, realm, request, success=True, method=method)
    fresh = db.users.find_one({"_id": user["_id"]})
    if method == "recovery_code":
        remaining = len((fresh.get("two_factor") or {}).get("recovery_code_hashes") or [])
        add_in_app(
            user["_id"],
            "security",
            "Recovery code used",
            f"A recovery code was used to sign in to your account. {remaining} recovery code(s) remain.",
            frontend_link("client-settings"),
        )
        send_email(
            user["email"],
            "FundX Network security alert: recovery code used",
            "account_security",
            "A recovery code was used to sign in",
            f"A two-factor recovery code was used to sign in to your FundX Network account. {remaining} recovery code(s) remain. If this wasn't you, reset your password and contact support immediately.",
            details=[("Account", user["email"]), ("Area", "Admin Panel" if realm == "admin" else "Client Area")],
            user_id=user["_id"],
        )
    return {
        "message": "Signed in successfully.",
        "user": user_public(fresh),
        "area": realm,
        "realm": realm,
        "method": method,
        **session,
    }


# ------------------------------------------------------------------ sessions & activity


@router.get("/sessions")
def list_sessions(request: Request, area: str | None = None) -> dict[str, Any]:
    realm, user = _account(request, area)
    now = utcnow()
    current_sid = current_session_id(request, realm)
    seen: set[str] = set()
    items: list[dict[str, Any]] = []
    docs = db.refresh_tokens.find(
        {"user_id": user["_id"], "revoked": False, "expires_at": {"$gt": now}}
    ).sort("created_at", -1)
    for doc in docs:
        sid = doc.get("session_id") or doc.get("jti")
        if not sid or sid in seen:
            continue
        seen.add(sid)
        items.append(
            {
                "id": sid,
                "created_at": doc.get("session_started_at") or doc.get("created_at"),
                "last_active_at": doc.get("last_used_at") or doc.get("created_at"),
                "expires_at": doc.get("expires_at"),
                "ip": doc.get("ip", ""),
                "device": device_label(doc.get("user_agent")),
                "current": sid == current_sid,
            }
        )
    return {"items": items, "count": len(items), "realm": realm}


@router.delete("/sessions/{session_id}")
def end_session(session_id: str, request: Request, response: Response, area: str | None = None) -> dict[str, Any]:
    realm, user = _account(request, area)
    changed = revoke_session(user["_id"], session_id)
    if changed == 0:
        api_error(404, "SESSION_NOT_FOUND", "That session was not found or has already ended.")
    is_current = current_session_id(request, realm) == session_id
    if is_current:
        clear_session_cookies(response, request, realm)
    record_login_activity(user, realm, request, event="session_revoked", method="session", reason="device" if not is_current else "current_device")
    return {"message": "That device has been signed out.", "current": is_current, "realm": realm}


@router.post("/logout-all")
def logout_all(request: Request, response: Response, area: str | None = None) -> dict[str, Any]:
    realm, user = _account(request, area)
    revoke_all_sessions(user["_id"])
    clear_session_cookies(response, request, realm)
    record_login_activity(user, realm, request, event="logout", method="all_devices")
    return {"message": "Signed out of all devices.", "realm": realm}


@router.get("/login-activity")
def list_login_activity(request: Request, area: str | None = None, limit: int = 25) -> dict[str, Any]:
    realm, user = _account(request, area)
    limit = min(100, max(1, limit))
    docs = db.login_history.find({"user_id": user["_id"], "realm": realm}).sort("created_at", -1).limit(limit)
    items = [
        {
            "id": str(doc["_id"]),
            "event": doc.get("event", "login"),
            "method": doc.get("method", "password"),
            "success": bool(doc.get("success")),
            "reason": doc.get("reason"),
            "ip": doc.get("ip", ""),
            "device": device_label(doc.get("user_agent")),
            "created_at": doc.get("created_at"),
        }
        for doc in docs
    ]
    return {"items": items, "realm": realm}
