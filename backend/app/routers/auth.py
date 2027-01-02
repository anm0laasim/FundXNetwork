import logging
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel, EmailStr, Field

from ..config import settings
from ..db import db
from ..email_service import add_in_app, email_delivery_ok, send_email
from ..security import (
    CHALLENGE_MINUTES,
    COOKIE_NAMES,
    REALM_ADMIN,
    REALM_CLIENT,
    access_expires_in,
    clear_session_cookies,
    consume_email_token,
    create_2fa_challenge,
    create_email_token,
    find_used_email_token,
    get_current_user,
    hash_password,
    issue_session,
    normalize_area,
    normalize_email,
    optional_user,
    record_login_activity,
    revoke_all_sessions,
    revoke_refresh_token,
    rotate_session,
    user_public,
    validate_password,
    verify_password,
)
from ..services import frontend_link
from ..utils import api_error, clean_str, utcnow

router = APIRouter(prefix="/auth", tags=["auth"])

log = logging.getLogger("fundx.auth")

FAILED_LOGIN_LIMIT = 5
FAILED_LOGIN_WINDOW = timedelta(minutes=15)
VERIFICATION_COOLDOWN_SECONDS = 45


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: str
    confirm_password: str
    discord_username: str | None = Field(default=None, max_length=80)


class EmailIn(BaseModel):
    email: EmailStr
    area: str | None = Field(default=None, max_length=20)


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)
    remember_me: bool = False
    area: str | None = Field(default=None, max_length=20)


class ResetIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str
    confirm_password: str


def _email_failure_message(email: str, kind: str) -> str:
    return (
        f"We couldn't send the {kind} email to {email}. Please try again in a moment. "
        f"If this keeps happening, contact {settings.support_email}."
    )


def _send_verification(user: dict[str, Any], request: Request) -> dict[str, Any]:
    raw = create_email_token(user["_id"], "verification", 24 * 60)
    link = frontend_link(f"verify-email?token={raw}", request)
    return send_email(
        user["email"],
        "Verify your FundX Network email",
        "email_verification",
        "Verify your email address",
        "Confirm your email address to activate your FundX Network account and access your dashboard.",
        cta_label="Verify my email",
        cta_url=link,
        details=[("Account", user["email"]), ("Link expires", "In 24 hours")],
        footnote="If you did not create a FundX Network account, you can safely ignore this email.",
        user_id=user["_id"],
    )


def _email_in_use_error() -> None:
    api_error(
        409,
        "EMAIL_IN_USE",
        "An account with this email already exists. If you haven't verified it yet, use \"Resend verification email\" to get a new link.",
        {"email": "Email already registered"},
    )


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterIn, request: Request) -> dict[str, Any]:
    full_name = " ".join(clean_str(payload.full_name, 80).split())
    email = normalize_email(payload.email)
    if len(full_name) < 2:
        api_error(422, "VALIDATION_ERROR", "Enter your full name.", {"full_name": "Enter at least 2 characters"})
    validate_password(payload.password)
    if payload.password != payload.confirm_password:
        api_error(422, "PASSWORD_MISMATCH", "Passwords do not match.", {"confirm_password": "Passwords do not match"})
    discord = clean_str(payload.discord_username, 80)

    if db.users.find_one({"email": email, "realm": REALM_CLIENT}):
        _email_in_use_error()

    now = utcnow()
    user = {
        "full_name": full_name,
        "email": email,
        "password_hash": hash_password(payload.password),
        "discord_username": discord,
        "role": "user",
        "realm": REALM_CLIENT,
        "is_verified": False,
        "verified_at": None,
        "status": "active",
        "created_at": now,
        "updated_at": now,
        "last_login_at": None,
        "two_factor": {
            "enabled": False,
            "secret_enc": None,
            "pending_secret_enc": None,
            "recovery_code_hashes": [],
        },
        "failed_login_attempts": 0,
        "first_failed_login_at": None,
        "last_failed_login_at": None,
        "locked_until": None,
        "token_gen": 0,
    }
    try:
        db.users.insert_one(user)
    except Exception as exc:  # DuplicateKeyError
        if "duplicate key" in str(exc).lower() or exc.__class__.__name__ == "DuplicateKeyError":
            _email_in_use_error()
        raise

    # The account exists from this point on, even if the email provider is down.
    # A failed send is reported as such and can be retried with
    # /auth/resend-verification without registering again.
    verification = _send_verification(user, request)
    delivered = email_delivery_ok(verification)
    if delivered:
        db.users.update_one(
            {"_id": user["_id"]}, {"$set": {"verification_sent_at": utcnow(), "updated_at": utcnow()}}
        )
        send_email(
            email,
            "Welcome to FundX Network",
            "registration",
            f"Welcome, {full_name.split()[0]}!",
            "Your FundX Network account has been created. Verify your email address to activate your account, then explore the $10, $25 and $50 participation packages.",
            details=[("Account", email)],
            user_id=user["_id"],
        )
        message = f"Verification email sent to {email}. Check your inbox and spam folder to activate your account."
    else:
        log.error("Verification email failed for new account %s: %s", email, verification.get("error"))
        message = (
            f"Your account was created, but the verification email could not be sent to {email} right now. "
            f"Use \"Resend verification email\" to try again, or contact {settings.support_email}."
        )
    return {
        "message": message,
        "requires_verification": True,
        "account_created": True,
        "email": email,
        "email_delivered": delivered,
        "email_status": verification.get("status"),
        "email_error": None if delivered else verification.get("error"),
    }


def _verify_email_token(token: str) -> dict[str, Any]:
    token_doc = consume_email_token(token, "verification")
    if not token_doc:
        used_token = find_used_email_token(token, "verification")
        user = None
        if used_token:
            user = db.users.find_one(
                {
                    "_id": used_token["user_id"],
                    "realm": REALM_CLIENT,
                    "status": "active",
                    "is_verified": True,
                }
            )
        if user:
            return {"message": "Email already verified. You can now sign in."}
        api_error(400, "INVALID_TOKEN", "This verification link is invalid or has expired. Request a new one.")
    user = db.users.find_one({"_id": token_doc["user_id"]})
    if not user:
        api_error(400, "INVALID_TOKEN", "This verification link is invalid or has expired. Request a new one.")
    now = utcnow()
    db.email_tokens.update_many(
        {"user_id": user["_id"], "kind": "verification", "used_at": None}, {"$set": {"used_at": now}}
    )
    if not user.get("is_verified"):
        db.users.update_one(
            {"_id": user["_id"]},
            {"$set": {"is_verified": True, "verified_at": now, "updated_at": now, "verification_sent_at": None}},
        )
        add_in_app(
            user["_id"],
            "account",
            "Email verified",
            "Your email address is verified. You can now sign in and explore packages.",
            frontend_link("client-dashboard"),
        )
    return {"message": "Email verified successfully. You can now sign in."}


@router.post("/verify-email")
def verify_email_post(payload: TokenIn) -> dict[str, Any]:
    return _verify_email_token(payload.token)


@router.get("/verify-email")
def verify_email_get(token: str = "") -> dict[str, Any]:
    if not token:
        api_error(400, "INVALID_TOKEN", "This verification link is invalid or has expired.")
    return _verify_email_token(token)


@router.post("/resend-verification")
def resend_verification(payload: EmailIn, request: Request) -> dict[str, Any]:
    email = normalize_email(payload.email)
    # Only client accounts are email-verified; admin accounts are created verified.
    user = db.users.find_one({"email": email, "realm": REALM_CLIENT})
    if not user or user.get("is_verified") or user.get("status") != "active":
        # Deliberately neutral so the endpoint cannot be used to probe accounts.
        return {
            "message": "If an account with that email exists and is not verified yet, a new verification email will be sent.",
            "email_delivered": False,
        }
    now = utcnow()
    sent_at = user.get("verification_sent_at")
    if sent_at:
        elapsed = (now - sent_at).total_seconds()
        if elapsed < VERIFICATION_COOLDOWN_SECONDS:
            wait = max(1, int(VERIFICATION_COOLDOWN_SECONDS - elapsed) + 1)
            api_error(
                429,
                "VERIFICATION_COOLDOWN",
                f"Please wait {wait} seconds before requesting another verification email.",
            )
    result = _send_verification(user, request)
    if not email_delivery_ok(result):
        log.error("Verification email resend failed for %s: %s", email, result.get("error"))
        api_error(502, "EMAIL_DELIVERY_FAILED", _email_failure_message(email, "verification"))
    db.users.update_one(
        {"_id": user["_id"]}, {"$set": {"verification_sent_at": utcnow(), "updated_at": utcnow()}}
    )
    return {
        "message": f"A new verification email has been sent to {email}. Check your inbox and spam folder.",
        "email_delivered": True,
        "email_status": result.get("status"),
    }


def _register_failed_login(user: dict[str, Any], now) -> None:
    window_start = user.get("first_failed_login_at")
    attempts = int(user.get("failed_login_attempts", 0))
    if not window_start or (now - window_start) > FAILED_LOGIN_WINDOW:
        update: dict[str, Any] = {
            "failed_login_attempts": 1,
            "first_failed_login_at": now,
            "locked_until": None,
            "last_failed_login_at": now,
            "updated_at": now,
        }
    else:
        attempts += 1
        update = {
            "failed_login_attempts": attempts,
            "last_failed_login_at": now,
            "updated_at": now,
        }
        if attempts >= FAILED_LOGIN_LIMIT:
            update["locked_until"] = now + FAILED_LOGIN_WINDOW
    db.users.update_one({"_id": user["_id"]}, {"$set": update})


@router.post("/login")
def login(payload: LoginIn, request: Request, response: Response) -> dict[str, Any]:
    email = normalize_email(payload.email)
    area = normalize_area(payload.area)
    now = utcnow()
    # Credentials are checked only against the account that belongs to the area
    # the visitor signed in from. The same email may exist in both areas.
    user = db.users.find_one({"email": email, "realm": area})
    if not user:
        api_error(401, "INVALID_CREDENTIALS", "Incorrect email or password.")

    locked_until = user.get("locked_until")
    if locked_until and locked_until > now:
        minutes = max(1, int((locked_until - now).total_seconds() // 60) + 1)
        api_error(
            429,
            "ACCOUNT_LOCKED",
            f"Too many failed sign-in attempts. Try again in {minutes} minute{'s' if minutes != 1 else ''}, or reset your password.",
        )

    if not verify_password(payload.password, user.get("password_hash", "")):
        _register_failed_login(user, now)
        record_login_activity(user, area, request, success=False, method="password", reason="invalid_password")
        api_error(401, "INVALID_CREDENTIALS", "Incorrect email or password.")

    if user.get("status") != "active":
        api_error(403, "ACCOUNT_SUSPENDED", "This account has been suspended. Please contact support.")
    if not user.get("is_verified"):
        api_error(403, "EMAIL_NOT_VERIFIED", "Please verify your email address before signing in.")

    if user.get("failed_login_attempts") or user.get("locked_until") or user.get("first_failed_login_at"):
        db.users.update_one(
            {"_id": user["_id"]},
            {
                "$set": {
                    "failed_login_attempts": 0,
                    "locked_until": None,
                    "first_failed_login_at": None,
                    "last_failed_login_at": None,
                }
            },
        )
        user = db.users.find_one({"_id": user["_id"]})

    two_factor = user.get("two_factor") or {}
    if two_factor.get("enabled") and two_factor.get("secret_enc"):
        create_2fa_challenge(user, request, response, bool(payload.remember_me), area)
        return {
            "message": "Enter the 6-digit code from your authenticator app to finish signing in.",
            "requires_2fa": True,
            "area": area,
            "realm": area,
            "challenge_expires_in": CHALLENGE_MINUTES * 60,
        }

    session = issue_session(user, request, response, payload.remember_me, realm=area)
    record_login_activity(user, area, request, success=True, method="password")
    fresh = db.users.find_one({"_id": user["_id"]})
    return {"message": "Signed in successfully.", "user": user_public(fresh), "area": area, **session}


@router.post("/refresh")
def refresh(request: Request, response: Response, area: str | None = None) -> dict[str, Any]:
    realm = normalize_area(area)
    session = rotate_session(request, response, realm)
    return {"message": "Session refreshed.", "area": realm, **session}


@router.post("/logout")
def logout(request: Request, response: Response, area: str | None = None) -> dict[str, Any]:
    realm = normalize_area(area)
    user = optional_user(request, realm)
    if user:
        record_login_activity(user, realm, request, event="logout", method="session")
    _, refresh_cookie = COOKIE_NAMES[realm]
    revoke_refresh_token(request.cookies.get(refresh_cookie))
    clear_session_cookies(response, request, realm)
    return {"message": "Signed out successfully."}


@router.post("/forgot-password")
def forgot_password(payload: EmailIn, request: Request) -> dict[str, Any]:
    email = normalize_email(payload.email)
    area = normalize_area(payload.area)
    user = db.users.find_one({"email": email, "realm": area})
    if user and user.get("status") == "active":
        raw = create_email_token(user["_id"], "password_reset", 30)
        link = frontend_link(f"reset-password?token={raw}", request)
        result = send_email(
            user["email"],
            "Reset your FundX Network password",
            "password_reset",
            "Reset your password",
            "We received a request to reset your FundX Network password. Use the button below to choose a new password.",
            cta_label="Reset my password",
            cta_url=link,
            details=[("Account", email), ("Area", "Admin Panel" if area == REALM_ADMIN else "Client Area"), ("Link expires", "In 30 minutes")],
            footnote="If you did not request a password reset, you can ignore this email. Your password will not change.",
            user_id=user["_id"],
        )
        if not email_delivery_ok(result):
            api_error(502, "EMAIL_DELIVERY_FAILED", _email_failure_message(email, "password reset"))
    return {"message": "If an account exists for that email in this area, a password reset link has been sent."}


@router.post("/reset-password")
def reset_password(payload: ResetIn) -> dict[str, Any]:
    validate_password(payload.new_password, "new_password")
    if payload.new_password != payload.confirm_password:
        api_error(422, "PASSWORD_MISMATCH", "Passwords do not match.", {"confirm_password": "Passwords do not match"})
    token_doc = consume_email_token(payload.token, "password_reset")
    if not token_doc:
        api_error(400, "INVALID_TOKEN", "This reset link is invalid or has expired. Request a new one.")
    user = db.users.find_one({"_id": token_doc["user_id"]})
    if not user:
        api_error(400, "INVALID_TOKEN", "This reset link is invalid or has expired. Request a new one.")
    now = utcnow()
    db.users.update_one(
        {"_id": user["_id"]},
        {
            "$set": {
                "password_hash": hash_password(payload.new_password),
                "updated_at": now,
                "failed_login_attempts": 0,
                "locked_until": None,
                "first_failed_login_at": None,
            }
        },
    )
    revoke_all_sessions(user["_id"])
    area = user.get("realm", REALM_CLIENT)
    add_in_app(user["_id"], "security", "Password changed", "Your password was reset. All previous sessions were signed out.", None)
    send_email(
        user["email"],
        "Your FundX Network password was changed",
        "password_changed",
        "Your password was changed",
        "Your FundX Network password was successfully reset and all previous sessions were signed out. If this wasn't you, contact support immediately.",
        user_id=user["_id"],
    )
    return {
        "message": "Your password has been reset. You can now sign in with your new password.",
        "area": area,
    }


@router.get("/me")
def me(request: Request, area: str | None = None) -> dict[str, Any]:
    realm = normalize_area(area)
    user = get_current_user(request, realm)
    return {"user": user_public(user), "expires_in": access_expires_in(request, realm), "realm": realm}
