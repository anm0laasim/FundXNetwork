import re

import pytest
from fastapi.testclient import TestClient

from app.db import db
from app.main import app
from app.two_factor import current_step, decrypt_secret, totp_code

ADMIN_EMAIL = "admin@fundxnetwork.com"
ADMIN_PASSWORD = "Admin-Test-Pass-2026!"
CLIENT_PASSWORD = "ClientPass-2026"
CLIENT_PASSWORD_2 = "ClientPass-2027-New"


def new_client() -> TestClient:
    return TestClient(app)


@pytest.fixture(autouse=True)
def _session(client, outbox):
    yield


def token_from_outbox(outbox, to: str, subject_contains: str) -> str:
    for mail in reversed(outbox):
        if mail["to"] == to and subject_contains.lower() in mail["subject"].lower():
            match = re.search(r"token=([A-Za-z0-9_\-]+)", mail["html"])
            if match:
                return match.group(1)
    raise AssertionError(f"No email with token found for {to} containing {subject_contains!r}")


def register_client(outbox, email: str, password: str = CLIENT_PASSWORD, full_name: str = "Test Client") -> TestClient:
    browser = new_client()
    res = browser.post(
        "/api/auth/register",
        json={"full_name": full_name, "email": email, "password": password, "confirm_password": password},
    )
    assert res.status_code == 201, res.text
    token = token_from_outbox(outbox, email, "Verify your FundX Network email")
    res = browser.post("/api/auth/verify-email", json={"token": token})
    assert res.status_code == 200, res.text
    return browser


def do_login(browser: TestClient, email: str, password: str, area: str = "client"):
    return browser.post(
        "/api/auth/login",
        json={"email": email, "password": password, "remember_me": False, "area": area},
    )


def client_account(email: str, realm: str = "client"):
    return db.users.find_one({"email": email, "realm": realm})


def raw_totp_secret(email: str, realm: str = "client") -> str:
    doc = client_account(email, realm)
    assert doc is not None
    return decrypt_secret(doc["two_factor"]["secret_enc"])


def enable_two_factor(browser: TestClient, email: str, password: str = CLIENT_PASSWORD):
    res = do_login(browser, email, password, "client")
    assert res.status_code == 200, res.text
    setup = browser.post("/api/auth/2fa/setup", json={"area": "client"})
    assert setup.status_code == 200, setup.text
    body = setup.json()
    secret = decrypt_secret(client_account(email)["two_factor"]["pending_secret_enc"])
    code = totp_code(secret, current_step())
    enabled = browser.post("/api/auth/2fa/enable", json={"code": code, "area": "client"})
    assert enabled.status_code == 200, enabled.text
    return body, enabled.json()["recovery_codes"], secret


def login_with_2fa(browser: TestClient, email: str, password: str = CLIENT_PASSWORD, area: str = "client"):
    first = do_login(browser, email, password, area)
    assert first.status_code == 200, first.text
    assert first.json().get("requires_2fa") is True
    return first


# ---------------------------------------------------------------------------
# Production documentation access
# ---------------------------------------------------------------------------


def test_production_cors_keeps_exact_website_origin_and_rejects_wildcards(monkeypatch):
    from app.config import Settings

    monkeypatch.setenv("VERCEL_ENV", "production")
    monkeypatch.setenv("CORS_ORIGINS", "https://preview.example,http://localhost:3000,*")
    monkeypatch.setenv("ADMIN_EMAIL", "someone-else@example.com")
    production_settings = Settings()
    assert production_settings.cors_origins == [
        "https://preview.example",
        "https://fundxnetwork.vercel.app",
        "https://fundxnetwork.com",
    ]
    assert "*" not in production_settings.cors_origins
    assert production_settings.admin_email == "anmolaasim98@gmail.com"


def test_production_website_origin_can_submit_auth_request(client):
    response = new_client().post(
        "/api/auth/login",
        headers={"Origin": "https://fundxnetwork.vercel.app"},
        json={"email": "nonexistent-owner-probe@example.com", "password": "incorrect", "area": "admin"},
    )
    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "INVALID_CREDENTIALS"


def test_production_openapi_and_docs_are_not_registered(monkeypatch):
    from app.config import settings
    from app.main import create_app

    monkeypatch.setattr(settings, "environment", "production")
    production_app = create_app()
    browser = TestClient(production_app)
    assert browser.get("/api/docs").status_code == 404
    assert browser.get("/api/openapi.json").status_code == 404


def test_untrusted_origin_cannot_submit_api_mutation(client):
    response = new_client().post("/api/auth/logout", headers={"Origin": "https://attacker.example"})
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "ORIGIN_NOT_ALLOWED"


def test_shared_rate_limit_counter_increments_atomically(client):
    from datetime import datetime, timedelta, timezone

    from app.rate_limit import RateLimitMiddleware
    from app.db import db

    key = "rate-limit-test-counter"
    db.rate_limits.delete_one({"_id": key})
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=1)
    assert RateLimitMiddleware._increment(key, expires_at) == 1
    assert RateLimitMiddleware._increment(key, expires_at) == 2
    db.rate_limits.delete_one({"_id": key})


# ---------------------------------------------------------------------------
# Area separation
# ---------------------------------------------------------------------------


def test_client_payment_lookup_is_owner_scoped(client, outbox):
    from app.db import db

    first = register_client(outbox, "payment-owner@example.com")
    second = register_client(outbox, "payment-other@example.com")
    assert do_login(first, "payment-owner@example.com", CLIENT_PASSWORD).status_code == 200
    assert do_login(second, "payment-other@example.com", CLIENT_PASSWORD).status_code == 200
    payment = db.payments.insert_one(
        {
            "user_id": client_account("payment-owner@example.com")["_id"],
            "reference": "FX-OWNER-SCOPE-TEST",
            "status": "pending",
            "amount": 10,
            "proof": None,
        }
    )
    payment_id = str(payment.inserted_id)
    assert first.get(f"/api/payments/{payment_id}").status_code == 200
    assert second.get(f"/api/payments/{payment_id}").status_code == 404
    db.payments.delete_one({"_id": payment.inserted_id})


def test_regular_admin_cannot_access_panel_or_escalate_privileges(client):
    from app.db import db
    from app.security import hash_password
    from app.utils import utcnow

    email = "restricted-admin@example.com"
    now = utcnow()
    result = db.users.insert_one(
        {
            "full_name": "Restricted Admin",
            "email": email,
            "password_hash": hash_password("RestrictedPass-2026"),
            "discord_username": "",
            "role": "admin",
            "realm": "admin",
            "is_verified": True,
            "verified_at": now,
            "status": "active",
            "created_at": now,
            "updated_at": now,
            "last_login_at": None,
        }
    )
    browser = new_client()
    login_result = do_login(browser, email, "RestrictedPass-2026", "admin")
    assert login_result.status_code == 200, login_result.text
    assert login_result.json()["user"]["role"] == "admin"
    assert browser.get("/api/admin/overview").status_code == 403
    attempt = browser.patch(f"/api/admin/users/{result.inserted_id}", json={"status": "active", "role": "owner"})
    assert attempt.status_code == 403
    assert db.users.find_one({"_id": result.inserted_id})["role"] == "admin"


def test_same_email_can_hold_separate_admin_and_client_accounts(client, outbox):
    # The seeded administrator uses ADMIN_EMAIL in the admin realm.
    browser = register_client(outbox, ADMIN_EMAIL, CLIENT_PASSWORD, "Owner Client Test")

    # Client-area sign-in with the client password opens the client identity only.
    res = do_login(browser, ADMIN_EMAIL, CLIENT_PASSWORD, "client")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["area"] == "client"
    assert body["realm"] == "client"
    assert body["user"]["realm"] == "client"
    assert body["user"]["role"] == "user"

    me = browser.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["realm"] == "client"
    assert browser.get("/api/dashboard").status_code == 200

    # A client session never unlocks admin APIs or the admin identity endpoint.
    blocked = browser.get("/api/admin/overview")
    assert blocked.status_code == 403
    assert blocked.json()["detail"]["code"] == "ADMIN_REQUIRED"
    assert browser.get("/api/auth/me", params={"area": "admin"}).status_code == 401

    # Admin credentials are checked against the admin account only: the client
    # password cannot sign in to the Admin Panel.
    assert do_login(new_client(), ADMIN_EMAIL, CLIENT_PASSWORD, "admin").status_code == 401

    # Admin sign-in in the same browser creates a separate admin session.
    admin_login = do_login(browser, ADMIN_EMAIL, ADMIN_PASSWORD, "admin")
    assert admin_login.status_code == 200, admin_login.text
    assert admin_login.json()["area"] == "admin"
    assert admin_login.json()["user"]["realm"] == "admin"
    assert admin_login.json()["user"]["role"] == "owner"
    assert browser.get("/api/admin/overview").status_code == 200

    # The client session is untouched by the admin sign-in.
    client_me = browser.get("/api/auth/me")
    assert client_me.status_code == 200
    assert client_me.json()["user"]["realm"] == "client"
    assert browser.get("/api/dashboard").status_code == 200
    assert browser.get("/api/auth/me", params={"area": "admin"}).json()["user"]["realm"] == "admin"

    # Signing in to the Client Area again never overwrites or downgrades the admin session.
    assert do_login(browser, ADMIN_EMAIL, CLIENT_PASSWORD, "client").status_code == 200
    assert browser.get("/api/admin/overview").status_code == 200

    # Signing out of the client area leaves the admin session alive.
    assert browser.post("/api/auth/logout", params={"area": "client"}).status_code == 200
    assert browser.get("/api/auth/me").status_code == 401
    assert browser.get("/api/dashboard").status_code == 401
    assert browser.get("/api/admin/overview").status_code == 200
    assert browser.post("/api/auth/logout", params={"area": "admin"}).status_code == 200
    assert browser.get("/api/admin/overview").status_code == 401


def test_admin_area_never_accepts_client_only_accounts_and_registration_stays_client(client, outbox):
    email = "client-only-area@example.com"
    register_client(outbox, email, CLIENT_PASSWORD)
    assert do_login(new_client(), email, CLIENT_PASSWORD, "admin").status_code == 401
    # The public registration endpoint always creates a client-realm account.
    doc = client_account(email)
    assert doc["realm"] == "client"
    assert doc["role"] == "user"
    # Registering the same email twice in the client realm is still rejected.
    again = new_client().post(
        "/api/auth/register",
        json={"full_name": "Duplicate", "email": email, "password": CLIENT_PASSWORD, "confirm_password": CLIENT_PASSWORD},
    )
    assert again.status_code == 409


# ---------------------------------------------------------------------------
# Two-factor authentication
# ---------------------------------------------------------------------------


def test_two_factor_setup_enable_login_and_recovery_codes(client, outbox):
    email = "two-factor-client@example.com"
    browser = register_client(outbox, email, CLIENT_PASSWORD)

    first = do_login(browser, email, CLIENT_PASSWORD, "client")
    assert first.status_code == 200, first.text
    assert first.json()["user"]["two_factor_enabled"] is False
    assert first.json()["user"]["two_factor_prompt"] is True

    status = browser.get("/api/auth/2fa/status").json()
    assert status["enabled"] is False

    setup = browser.post("/api/auth/2fa/setup", json={"area": "client"})
    assert setup.status_code == 200, setup.text
    setup_body = setup.json()
    assert setup_body["qr"].startswith("data:image/svg+xml;base64,")
    assert setup_body["otpauth_uri"].startswith("otpauth://totp/")
    assert setup_body["secret"]

    # The pending secret is stored encrypted, never as plaintext.
    stored = client_account(email)["two_factor"]
    assert stored["pending_secret_enc"] and stored["pending_secret_enc"] != setup_body["secret"].replace(" ", "")
    secret = decrypt_secret(stored["pending_secret_enc"])

    # The secret is not exposed by any regular profile response.
    me = browser.get("/api/auth/me").json()
    assert secret not in str(me)
    assert "secret" not in me["user"]

    # A wrong code does not activate 2FA.
    bad = browser.post("/api/auth/2fa/enable", json={"code": "000000", "area": "client"})
    assert bad.status_code == 400
    assert client_account(email)["two_factor"].get("enabled") is not True

    good_code = totp_code(secret, current_step())
    enabled = browser.post("/api/auth/2fa/enable", json={"code": good_code, "area": "client"})
    assert enabled.status_code == 200, enabled.text
    codes = enabled.json()["recovery_codes"]
    assert len(codes) == 10 and len(set(codes)) == 10
    stored = client_account(email)["two_factor"]
    assert stored["enabled"] is True
    assert stored["secret_enc"] and stored["secret_enc"] != secret
    # Recovery codes are stored hashed, never as plaintext.
    stored_hashes = stored["recovery_code_hashes"]
    assert len(stored_hashes) == 10
    assert all(len(h) == 64 for h in stored_hashes)
    assert set(codes).isdisjoint(set(stored_hashes))

    # Next sign-in requires a code and does not create a session yet.
    assert browser.post("/api/auth/logout").status_code == 200
    first = login_with_2fa(browser, email)
    assert "user" not in first.json()
    assert first.json()["area"] == "client"
    assert browser.get("/api/auth/me").status_code == 401

    # Wrong code rejected; wrong code five times locks the challenge.
    assert browser.post("/api/auth/2fa/verify", json={"code": "111111", "area": "client"}).status_code == 400

    fresh_code = totp_code(secret, current_step())
    verified = browser.post("/api/auth/2fa/verify", json={"code": fresh_code, "area": "client"})
    assert verified.status_code == 200, verified.text
    assert verified.json()["user"]["realm"] == "client"
    assert verified.json()["user"]["two_factor_enabled"] is True
    assert verified.json()["method"] == "authenticator"

    me = browser.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["two_factor_enabled"] is True
    assert me.json()["user"]["two_factor_prompt"] is False

    # The same TOTP code cannot be replayed for another sign-in.
    assert browser.post("/api/auth/logout").status_code == 200
    login_with_2fa(browser, email)
    replay = browser.post("/api/auth/2fa/verify", json={"code": fresh_code, "area": "client"})
    assert replay.status_code == 400

    # A recovery code completes sign-in and is consumed.
    recovery_code = codes[0]
    recovered = browser.post("/api/auth/2fa/verify", json={"code": recovery_code, "area": "client"})
    assert recovered.status_code == 200, recovered.text
    assert recovered.json()["method"] == "recovery_code"
    assert recovered.json()["user"]["recovery_codes_remaining"] == 9
    assert browser.get("/api/auth/me").status_code == 200

    # Reusing the consumed recovery code fails.
    assert browser.post("/api/auth/logout").status_code == 200
    login_with_2fa(browser, email)
    reused = browser.post("/api/auth/2fa/verify", json={"code": recovery_code, "area": "client"})
    assert reused.status_code == 400

    # Five wrong codes invalidate the pending challenge entirely.
    for _ in range(4):
        assert browser.post("/api/auth/2fa/verify", json={"code": "222222", "area": "client"}).status_code == 400
    locked = browser.post("/api/auth/2fa/verify", json={"code": "222222", "area": "client"})
    assert locked.status_code == 429
    assert locked.json()["detail"]["code"] == "TOO_MANY_ATTEMPTS"

    # Direct API access is impossible without completing the challenge.
    assert browser.get("/api/auth/me").status_code == 401
    assert browser.get("/api/dashboard").status_code == 401
    assert browser.post("/api/auth/refresh", params={"area": "client"}).status_code == 401


def test_two_factor_regenerate_and_disable_require_identity(client, outbox):
    email = "two-factor-manage@example.com"
    browser = register_client(outbox, email, CLIENT_PASSWORD)
    _, old_codes, secret = enable_two_factor(browser, email)
    assert browser.get("/api/auth/2fa/status").json()["enabled"] is True

    code_now = totp_code(secret, current_step())
    wrong_pw = browser.post(
        "/api/auth/2fa/recovery-codes/regenerate",
        json={"password": "WrongPassword-123", "code": code_now, "area": "client"},
    )
    assert wrong_pw.status_code == 400
    assert wrong_pw.json()["detail"]["code"] == "INVALID_PASSWORD"

    regenerated = browser.post(
        "/api/auth/2fa/recovery-codes/regenerate",
        json={"password": CLIENT_PASSWORD, "code": totp_code(secret, current_step()), "area": "client"},
    )
    assert regenerated.status_code == 200, regenerated.text
    new_codes = regenerated.json()["recovery_codes"]
    assert len(new_codes) == 10 and set(new_codes).isdisjoint(set(old_codes))

    # Old recovery codes stop working after regeneration.
    assert browser.post("/api/auth/logout").status_code == 200
    login_with_2fa(browser, email)
    assert browser.post("/api/auth/2fa/verify", json={"code": old_codes[0], "area": "client"}).status_code == 400
    assert browser.post("/api/auth/2fa/verify", json={"code": totp_code(secret, current_step()), "area": "client"}).status_code == 200

    # Disabling requires the password and a valid authenticator code.
    assert browser.post("/api/auth/2fa/disable", json={"password": CLIENT_PASSWORD, "code": "999999", "area": "client"}).status_code == 400
    assert browser.post("/api/auth/2fa/disable", json={"password": "WrongPassword-123", "code": totp_code(secret, current_step()), "area": "client"}).status_code == 400
    disabled = browser.post(
        "/api/auth/2fa/disable",
        json={"password": CLIENT_PASSWORD, "code": totp_code(secret, current_step()), "area": "client"},
    )
    assert disabled.status_code == 200, disabled.text
    assert browser.get("/api/auth/2fa/status").json()["enabled"] is False

    # Once disabled, sign-in no longer asks for a code and the secret is gone.
    assert browser.post("/api/auth/logout").status_code == 200
    login = do_login(browser, email, CLIENT_PASSWORD, "client")
    assert login.status_code == 200
    assert login.json().get("requires_2fa") is None
    assert "user" in login.json()
    stored = client_account(email)["two_factor"]
    assert stored.get("enabled") is False
    assert stored.get("secret_enc") is None
    assert not stored.get("recovery_code_hashes")


def test_two_factor_does_not_cross_between_realm_accounts(client, outbox):
    # Enable 2FA on a client account whose email matches the admin account:
    # the admin account is unaffected and the client challenge is scoped.
    email = "two-factor-shared@example.com"
    from app.security import hash_password
    from app.utils import utcnow

    now = utcnow()
    db.users.delete_many({"email": email, "realm": "admin"})
    db.users.insert_one(
        {
            "full_name": "Shared Email Admin",
            "email": email,
            "password_hash": hash_password("AdminPass-2026-Xyz"),
            "discord_username": "",
            "role": "admin",
            "realm": "admin",
            "is_verified": True,
            "verified_at": now,
            "status": "active",
            "created_at": now,
            "updated_at": now,
            "last_login_at": None,
        }
    )

    browser = register_client(outbox, email, CLIENT_PASSWORD)
    enable_two_factor(browser, email)

    # Client sign-in now needs 2FA...
    assert browser.post("/api/auth/logout").status_code == 200
    login_with_2fa(browser, email, CLIENT_PASSWORD, "client")

    # ...while the admin account with the same email signs in normally.
    admin_login = do_login(new_client(), email, "AdminPass-2026-Xyz", "admin")
    assert admin_login.status_code == 200, admin_login.text
    assert admin_login.json().get("requires_2fa") is None
    assert admin_login.json()["user"]["realm"] == "admin"


# ---------------------------------------------------------------------------
# Password recovery, lockout, sessions & activity
# ---------------------------------------------------------------------------


def test_forgot_and_reset_password_are_scoped_to_one_area(client, outbox):
    email = "reset-scope@example.com"
    browser = register_client(outbox, email, CLIENT_PASSWORD)
    assert do_login(new_client(), email, CLIENT_PASSWORD, "client").status_code == 200

    anon = new_client()
    res = anon.post("/api/auth/forgot-password", json={"email": email, "area": "client"})
    assert res.status_code == 200, res.text
    raw = token_from_outbox(outbox, email, "Reset your FundX Network password")

    reset = anon.post(
        "/api/auth/reset-password",
        json={"token": raw, "new_password": CLIENT_PASSWORD_2, "confirm_password": CLIENT_PASSWORD_2},
    )
    assert reset.status_code == 200, reset.text
    assert reset.json()["area"] == "client"
    assert do_login(new_client(), email, CLIENT_PASSWORD, "client").status_code == 401
    assert do_login(new_client(), email, CLIENT_PASSWORD_2, "client").status_code == 200

    # A reset link is single-use.
    again = anon.post(
        "/api/auth/reset-password",
        json={"token": raw, "new_password": "AnotherPass-2028", "confirm_password": "AnotherPass-2028"},
    )
    assert again.status_code == 400

    # Admin realm does not see the client account and never resets it.
    admin_forgot = anon.post("/api/auth/forgot-password", json={"email": email, "area": "admin"})
    assert admin_forgot.status_code == 200
    assert do_login(new_client(), email, CLIENT_PASSWORD_2, "client").status_code == 200


def test_repeated_failed_logins_lock_account_until_password_reset(client, outbox):
    email = "lockout-client@example.com"
    register_client(outbox, email, CLIENT_PASSWORD)

    for _ in range(5):
        bad = do_login(new_client(), email, "WrongPassword-000", "client")
        assert bad.status_code == 401
        assert bad.json()["detail"]["code"] == "INVALID_CREDENTIALS"

    locked = do_login(new_client(), email, CLIENT_PASSWORD, "client")
    assert locked.status_code == 429
    assert locked.json()["detail"]["code"] == "ACCOUNT_LOCKED"

    # Password reset clears the lockout.
    anon = new_client()
    assert anon.post("/api/auth/forgot-password", json={"email": email, "area": "client"}).status_code == 200
    raw = token_from_outbox(outbox, email, "Reset your FundX Network password")
    assert anon.post(
        "/api/auth/reset-password",
        json={"token": raw, "new_password": CLIENT_PASSWORD_2, "confirm_password": CLIENT_PASSWORD_2},
    ).status_code == 200
    assert do_login(new_client(), email, CLIENT_PASSWORD_2, "client").status_code == 200


def test_sessions_listing_revocation_activity_and_logout_everywhere(client, outbox):
    email = "sessions-client@example.com"
    register_client(outbox, email, CLIENT_PASSWORD)

    laptop = new_client()
    phone = new_client()
    assert do_login(laptop, email, CLIENT_PASSWORD, "client").status_code == 200
    assert do_login(phone, email, CLIENT_PASSWORD, "client").status_code == 200

    listed = laptop.get("/api/auth/sessions")
    assert listed.status_code == 200, listed.text
    items = listed.json()["items"]
    assert len(items) == 2
    assert sum(1 for i in items if i["current"]) == 1
    assert all(i["device"] for i in items)

    # Revoke the other device.
    other = next(i for i in items if not i["current"])
    revoked = laptop.delete(f"/api/auth/sessions/{other['id']}")
    assert revoked.status_code == 200, revoked.text
    assert revoked.json()["current"] is False
    assert phone.post("/api/auth/refresh", params={"area": "client"}).status_code == 401
    assert laptop.get("/api/auth/me").status_code == 200

    # Unknown session ids are rejected.
    assert laptop.delete("/api/auth/sessions/does-not-exist").status_code == 404

    # Signing out everywhere invalidates every device including this one.
    all_out = laptop.post("/api/auth/logout-all")
    assert all_out.status_code == 200, all_out.text
    assert laptop.get("/api/auth/me").status_code == 401
    assert phone.get("/api/auth/me").status_code == 401

    # A fresh sign-in still works, and the activity log recorded the events.
    fresh = new_client()
    assert do_login(fresh, email, "WrongPassword-000", "client").status_code == 401
    assert do_login(fresh, email, CLIENT_PASSWORD, "client").status_code == 200
    activity = fresh.get("/api/auth/login-activity").json()["items"]
    assert activity, activity
    assert activity[0]["event"] == "login" and activity[0]["success"] is True
    assert any(item["success"] is False for item in activity)
    assert any(item["event"] == "logout" for item in activity)
    assert all(item["device"] for item in activity)
