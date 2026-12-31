import re
from typing import Any

from bson import ObjectId
from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel, EmailStr, Field

from ..config import settings
from ..db import db
from ..email_service import add_in_app, email_delivery_ok, send_email
from ..security import (
    access_expires_in,
    clear_session_cookies,
    consume_email_token,
    create_email_token,
    get_current_user,
    hash_password,
    issue_session,
    normalize_email,
    revoke_all_sessions,
    revoke_refresh_token,
    rotate_session,
    user_public,
    validate_password,
    verify_password,
    REFRESH_COOKIE,
)
from ..services import frontend_link
from ..utils import api_error, clean_str, utcnow

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: str
    confirm_password: str
    discord_username: str | None = Field(default=None, max_length=80)


class EmailIn(BaseModel):
    email: EmailStr


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)
    remember_me: bool = False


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

    now = utcnow()
    user = {
        "full_name": full_name,
        "email": email,
        "password_hash": hash_password(payload.password),
        "discord_username": discord,
        "role": "user",
        "is_verified": False,
        "verified_at": None,
        "status": "active",
        "created_at": now,
        "updated_at": now,
        "last_login_at": None,
    }
    try:
        db.users.insert_one(user)
    except Exception as exc:  # DuplicateKeyError
        if "duplicate key" in str(exc).lower() or exc.__class__.__name__ == "DuplicateKeyError":
            api_error(409, "EMAIL_IN_USE", "An account with this email already exists.", {"email": "Email already registered"})
        raise

    verification = _send_verification(user, request)
    if not email_delivery_ok(verification):
        # Roll back the pending account so the visitor can retry registration
        # once email delivery is working, instead of being stuck unverified.
        db.email_tokens.delete_many({"user_id": user["_id"], "kind": "verification"})
        db.users.delete_one({"_id": user["_id"]})
        api_error(502, "EMAIL_DELIVERY_FAILED", _email_failure_message(email, "verification"))

    send_email(
        email,
        "Welcome to FundX Network",
        "registration",
        f"Welcome, {full_name.split()[0]}!",
        "Your FundX Network account has been created. Verify your email address to activate your account, then explore the $10, $25 and $50 participation packages.",
        details=[("Account", email)],
        user_id=user["_id"],
    )
    return {
        "message": f"Verification email sent to {email}. Check your inbox and spam folder to activate your account.",
        "requires_verification": True,
        "email": email,
        "email_status": verification.get("status"),
    }


def _verify_email_token(token: str) -> dict[str, Any]:
    token_doc = consume_email_token(token, "verification")
    if not token_doc:
        api_error(400, "INVALID_TOKEN", "This verification link is invalid or has expired. Request a new one.")
    user = db.users.find_one({"_id": token_doc["user_id"]})
    if not user:
        api_error(400, "INVALID_TOKEN", "This verification link is invalid or has expired. Request a new one.")
    if not user.get("is_verified"):
        now = utcnow()
        db.users.update_one(
            {"_id": user["_id"]}, {"$set": {"is_verified": True, "verified_at": now, "updated_at": now}}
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
    user = db.users.find_one({"email": email})
    if user and not user.get("is_verified") and user.get("status") == "active":
        result = _send_verification(user, request)
        if not email_delivery_ok(result):
            api_error(502, "EMAIL_DELIVERY_FAILED", _email_failure_message(email, "verification"))
        return {"message": f"A new verification email has been sent to {email}. Check your inbox and spam folder."}
    return {"message": "If the account exists and is not verified, a new verification email has been sent."}


@router.post("/login")
def login(payload: LoginIn, request: Request, response: Response) -> dict[str, Any]:
    email = normalize_email(payload.email)
    user = db.users.find_one({"email": email})
    if not user or not verify_password(payload.password, user.get("password_hash", "")):
        api_error(401, "INVALID_CREDENTIALS", "Incorrect email or password.")
    if user.get("status") != "active":
        api_error(403, "ACCOUNT_SUSPENDED", "This account has been suspended. Please contact support.")
    if not user.get("is_verified"):
        api_error(403, "EMAIL_NOT_VERIFIED", "Please verify your email address before signing in.")
    session = issue_session(user, request, response, payload.remember_me)
    user = db.users.find_one({"_id": user["_id"]})
    return {"message": "Signed in successfully.", "user": user_public(user), **session}


@router.post("/refresh")
def refresh(request: Request, response: Response) -> dict[str, Any]:
    session = rotate_session(request, response)
    return {"message": "Session refreshed.", **session}


@router.post("/logout")
def logout(request: Request, response: Response) -> dict[str, Any]:
    revoke_refresh_token(request.cookies.get(REFRESH_COOKIE))
    clear_session_cookies(response, request)
    return {"message": "Signed out successfully."}


@router.post("/forgot-password")
def forgot_password(payload: EmailIn, request: Request) -> dict[str, Any]:
    email = normalize_email(payload.email)
    user = db.users.find_one({"email": email})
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
            details=[("Account", email), ("Link expires", "In 30 minutes")],
            footnote="If you did not request a password reset, you can ignore this email. Your password will not change.",
            user_id=user["_id"],
        )
        if not email_delivery_ok(result):
            api_error(502, "EMAIL_DELIVERY_FAILED", _email_failure_message(email, "password reset"))
    return {"message": "If an account exists for that email, a password reset link has been sent."}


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
        {"_id": user["_id"]}, {"$set": {"password_hash": hash_password(payload.new_password), "updated_at": now}}
    )
    revoke_all_sessions(user["_id"])
    add_in_app(user["_id"], "security", "Password changed", "Your password was reset. All previous sessions were signed out.", None)
    send_email(
        user["email"],
        "Your FundX Network password was changed",
        "password_changed",
        "Your password was changed",
        "Your FundX Network password was successfully reset and all previous sessions were signed out. If this wasn't you, contact support immediately.",
        user_id=user["_id"],
    )
    return {"message": "Your password has been reset. You can now sign in with your new password."}


@router.get("/me")
def me(request: Request) -> dict[str, Any]:
    user = get_current_user(request)
    return {"user": user_public(user), "expires_in": access_expires_in(request)}
