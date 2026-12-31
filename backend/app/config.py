import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent

# Shared project env (managed by the Vercel project) wins over the local
# backend/.env file, and real process environment always wins over both.
for _candidate in (PROJECT_DIR / ".env.development.local", BACKEND_DIR / ".env"):
    if _candidate.exists():
        load_dotenv(_candidate, override=False)


def _is_local_url(url: str) -> bool:
    host = url.split("://", 1)[-1].split("/", 1)[0].split(":", 1)[0].lower()
    return host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"}


def _resolve_frontend_url() -> str:
    configured = os.environ.get("FRONTEND_URL", "").strip().rstrip("/")
    if configured and not _is_local_url(configured):
        return configured
    for key in ("PUBLIC_APP_URL", "VERCEL_PROJECT_PRODUCTION_URL", "VERCEL_URL"):
        value = os.environ.get(key, "").strip().rstrip("/")
        if value:
            return value if value.startswith(("http://", "https://")) else f"https://{value}"
    return configured or "http://localhost:3000"


def _bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    try:
        return int(raw) if raw is not None and raw.strip() != "" else default
    except ValueError:
        return default


class Settings:
    def __init__(self) -> None:
        self.mongodb_uri: str = os.environ.get("MONGODB_URI", "").strip()
        self.mongodb_db_name: str = os.environ.get("MONGODB_DB_NAME", "fundx_network").strip() or "fundx_network"

        self.jwt_secret: str = os.environ.get("JWT_SECRET", os.environ.get("BETTER_AUTH_SECRET", "")).strip()
        self.access_token_minutes: int = _int("ACCESS_TOKEN_MINUTES", 30)
        self.refresh_token_days: int = _int("REFRESH_TOKEN_DAYS", 14)
        self.refresh_token_remember_days: int = _int("REFRESH_TOKEN_REMEMBER_DAYS", 30)

        self.frontend_url: str = _resolve_frontend_url()
        self.backend_url: str = os.environ.get("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")
        self.cors_origins: list[str] = [
            o.strip().rstrip("/")
            for o in os.environ.get(
                "CORS_ORIGINS", f"{self.frontend_url},http://localhost:3000,http://127.0.0.1:3000"
            ).split(",")
            if o.strip()
        ]
        self.cookie_secure: str = os.environ.get("COOKIE_SECURE", "auto").strip().lower()
        cookie_samesite = os.environ.get("COOKIE_SAMESITE", "auto").strip().lower()
        self.cookie_samesite: str = cookie_samesite if cookie_samesite in {"auto", "lax", "none"} else "auto"

        self.resend_api_key: str = os.environ.get("RESEND_API_KEY", "").strip()
        self.resend_email_domain: str = os.environ.get("RESEND_EMAIL_DOMAIN", "").strip()
        self.email_from: str = os.environ.get("EMAIL_FROM", "").strip()
        self.email_dev_mode: bool = _bool("EMAIL_DEV_MODE", False)
        self.support_email: str = os.environ.get("SUPPORT_EMAIL", "support.fundxnetwork@gmail.com").strip()
        # Used only while the configured sender domain is not verified in Resend,
        # because Resend rejects every message sent from an unverified domain.
        # Resend's test address still delivers to the Resend account owner, so
        # verification keeps working for that account until DNS is verified.
        # Set EMAIL_FALLBACK_FROM=none to disable the fallback.
        fallback_from = os.environ.get("EMAIL_FALLBACK_FROM", "FundX Network <onboarding@resend.dev>").strip()
        self.email_fallback_from: str = "" if fallback_from.lower() in {"none", "off", "false"} else fallback_from

        self.upload_dir: str = os.environ.get("UPLOAD_DIR", str(BACKEND_DIR / "uploads"))
        self.max_upload_mb: int = _int("MAX_UPLOAD_MB", 5)
        self.max_upload_bytes: int = self.max_upload_mb * 1024 * 1024
        self.s3_bucket: str = os.environ.get("S3_BUCKET", "").strip()
        self.s3_prefix: str = os.environ.get("S3_PREFIX", "fundx-proofs").strip("/")
        self.blob_token: str = os.environ.get("BLOB_READ_WRITE_TOKEN", "").strip()
        self.storage_backend: str = os.environ.get("STORAGE_BACKEND", "auto").strip().lower() or "auto"

        self.admin_email: str = os.environ.get("ADMIN_EMAIL", "admin@fundxnetwork.com").strip().lower()
        self.admin_password: str = os.environ.get("ADMIN_PASSWORD", "").strip()
        self.admin_name: str = os.environ.get("ADMIN_NAME", "FundX Admin").strip()

        self.seed_data: bool = _bool("SEED_DATA", True)
        self.rate_limit_enabled: bool = _bool("RATE_LIMIT_ENABLED", True)

        self.totp_issuer: str = os.environ.get("TOTP_ISSUER", "FundX Network").strip() or "FundX Network"
        # Dedicated key material for encrypting TOTP secrets at rest and peppering
        # recovery-code hashes. Falls back to a key derived from the JWT secret so
        # existing deployments work without new configuration.
        self.two_factor_key: str = os.environ.get("TWO_FACTOR_ENCRYPTION_KEY", "").strip()

    @property
    def email_from_address(self) -> str:
        if self.email_from:
            return self.email_from
        domain = self.resend_email_domain or "fundxnetwork.com"
        return f"FundX Network <noreply@{domain}>"

    @property
    def email_delivery_mode(self) -> str:
        if self.email_dev_mode:
            return "dev_outbox"
        return "resend" if self.resend_api_key else "unconfigured"


settings = Settings()

if not settings.mongodb_uri:
    raise RuntimeError("MONGODB_URI is not set. Add it to backend/.env or the project environment.")
if not settings.jwt_secret:
    raise RuntimeError("JWT_SECRET is not set. Add a strong random secret to backend/.env.")
