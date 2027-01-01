import os
from pathlib import Path
from urllib.parse import urlparse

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
    return "https://fundxnetwork.vercel.app"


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

        self.environment: str = os.environ.get("VERCEL_ENV", os.environ.get("ENVIRONMENT", "development")).strip().lower()
        self.frontend_url: str = _resolve_frontend_url()
        self.backend_url: str = os.environ.get("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")
        default_origins = self.frontend_url
        if self.environment != "production":
            default_origins += ",http://localhost:3000,http://127.0.0.1:3000"
        configured_origins = os.environ.get("CORS_ORIGINS", default_origins).split(",")
        if self.environment == "production":
            configured_origins.extend((self.frontend_url, "https://fundxnetwork.com"))
        self.cors_origins: list[str] = []
        for origin in configured_origins:
            origin = origin.strip().rstrip("/").lower()
            if origin == "*":
                continue
            parsed = urlparse(origin)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.path
                or parsed.query
                or parsed.fragment
            ):
                continue
            if self.environment == "production" and parsed.hostname.lower() in {"localhost", "127.0.0.1", "::1"}:
                continue
            self.cors_origins.append(origin)
        self.cookie_secure: str = os.environ.get("COOKIE_SECURE", "auto").strip().lower()
        cookie_samesite = os.environ.get("COOKIE_SAMESITE", "auto").strip().lower()
        self.cookie_samesite: str = cookie_samesite if cookie_samesite in {"auto", "lax", "none"} else "auto"

        self.resend_api_key: str = os.environ.get("RESEND_API_KEY", "").strip()
        self.resend_email_domain: str = os.environ.get("RESEND_EMAIL_DOMAIN", "").strip()
        self.email_from: str = os.environ.get("EMAIL_FROM", "").strip()
        self.email_provider: str = os.environ.get("EMAIL_PROVIDER", "auto").strip().lower() or "auto"
        self.gmail_smtp_user: str = os.environ.get("GMAIL_SMTP_USER", "").strip()
        self.gmail_app_password: str = os.environ.get("GMAIL_APP_PASSWORD", "").replace(" ", "")
        self.gmail_smtp_host: str = os.environ.get("GMAIL_SMTP_HOST", "smtp.gmail.com").strip()
        self.gmail_smtp_port: int = _int("GMAIL_SMTP_PORT", 465)
        self.email_dev_mode: bool = _bool("EMAIL_DEV_MODE", False)
        self.support_email: str = os.environ.get("SUPPORT_EMAIL", "support.fundxnetwork@gmail.com").strip()

        self.upload_dir: str = os.environ.get("UPLOAD_DIR", str(BACKEND_DIR / "uploads"))
        self.max_upload_mb: int = _int("MAX_UPLOAD_MB", 5)
        self.max_upload_bytes: int = self.max_upload_mb * 1024 * 1024
        self.s3_bucket: str = os.environ.get("S3_BUCKET", "").strip()
        self.s3_prefix: str = os.environ.get("S3_PREFIX", "fundx-proofs").strip("/")
        self.blob_token: str = os.environ.get("BLOB_READ_WRITE_TOKEN", "").strip()
        self.storage_backend: str = os.environ.get("STORAGE_BACKEND", "auto").strip().lower() or "auto"

        configured_admin_email = os.environ.get("ADMIN_EMAIL", "anmolaasim98@gmail.com").strip().lower()
        self.admin_email: str = "anmolaasim98@gmail.com" if self.environment == "production" else configured_admin_email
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
        if self.email_delivery_mode == "gmail_smtp" and self.gmail_smtp_user:
            return f"FundX Network <{self.gmail_smtp_user}>"
        if self.email_from:
            return self.email_from
        return ""

    @property
    def email_delivery_mode(self) -> str:
        if self.email_dev_mode:
            return "dev_outbox"
        if self.email_provider == "gmail" or (self.email_provider == "auto" and self.gmail_smtp_user and self.gmail_app_password):
            return "gmail_smtp"
        if self.email_provider in {"auto", "resend"} and self.resend_api_key:
            return "resend"
        return "unconfigured"


settings = Settings()

if not settings.mongodb_uri:
    raise RuntimeError("MONGODB_URI is not set. Add it to backend/.env or the project environment.")
if not settings.jwt_secret:
    raise RuntimeError("JWT_SECRET is not set. Add a strong random secret to backend/.env.")
