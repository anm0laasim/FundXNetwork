import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent

# Load local backend env first, then the shared project env file. Existing
# process environment always wins (load_dotenv override=False).
for _candidate in (BACKEND_DIR / ".env", PROJECT_DIR / ".env.development.local"):
    if _candidate.exists():
        load_dotenv(_candidate, override=False)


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

        self.frontend_url: str = os.environ.get("FRONTEND_URL", "http://localhost:3000").rstrip("/")
        self.backend_url: str = os.environ.get("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")
        self.cors_origins: list[str] = [
            o.strip().rstrip("/")
            for o in os.environ.get(
                "CORS_ORIGINS", f"{self.frontend_url},http://localhost:3000,http://127.0.0.1:3000"
            ).split(",")
            if o.strip()
        ]
        self.cookie_secure: str = os.environ.get("COOKIE_SECURE", "auto").strip().lower()

        self.resend_api_key: str = os.environ.get("RESEND_API_KEY", "").strip()
        self.resend_email_domain: str = os.environ.get("RESEND_EMAIL_DOMAIN", "").strip()
        self.email_from: str = os.environ.get("EMAIL_FROM", "").strip()
        self.email_dev_mode: bool = _bool("EMAIL_DEV_MODE", False)
        self.support_email: str = os.environ.get("SUPPORT_EMAIL", "support.fundxnetwork@gmail.com").strip()

        self.upload_dir: str = os.environ.get("UPLOAD_DIR", str(BACKEND_DIR / "uploads"))
        self.max_upload_mb: int = _int("MAX_UPLOAD_MB", 5)
        self.max_upload_bytes: int = self.max_upload_mb * 1024 * 1024
        self.s3_bucket: str = os.environ.get("S3_BUCKET", "").strip()
        self.s3_prefix: str = os.environ.get("S3_PREFIX", "fundx-proofs").strip("/")

        self.admin_email: str = os.environ.get("ADMIN_EMAIL", "admin@fundxnetwork.com").strip().lower()
        self.admin_password: str = os.environ.get("ADMIN_PASSWORD", "").strip()
        self.admin_name: str = os.environ.get("ADMIN_NAME", "FundX Admin").strip()

        self.seed_data: bool = _bool("SEED_DATA", True)
        self.rate_limit_enabled: bool = _bool("RATE_LIMIT_ENABLED", True)

    @property
    def email_from_address(self) -> str:
        if self.email_from:
            return self.email_from
        domain = self.resend_email_domain or "fundxnetwork.com"
        return f"FundX Network <noreply@{domain}>"


settings = Settings()

if not settings.mongodb_uri:
    raise RuntimeError("MONGODB_URI is not set. Add it to backend/.env or the project environment.")
if not settings.jwt_secret:
    raise RuntimeError("JWT_SECRET is not set. Add a strong random secret to backend/.env.")
