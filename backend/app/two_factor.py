import base64
import hashlib
import hmac
import io
import re
import secrets
import struct
import time
from urllib.parse import quote, urlencode

import segno
from cryptography.fernet import Fernet, InvalidToken

from .config import settings

TOTP_STEP = 30
TOTP_DIGITS = 6
TOTP_DRIFT_STEPS = 1
RECOVERY_CODE_COUNT = 10
RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _key_material() -> str:
    return settings.two_factor_key or settings.jwt_secret


def _fernet() -> Fernet:
    digest = hashlib.sha256(("fx-2fa-v1:" + _key_material()).encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(secret: str) -> str:
    return _fernet().encrypt(secret.encode("utf-8")).decode("ascii")


def decrypt_secret(token: str | None) -> str:
    if not token:
        return ""
    try:
        return _fernet().decrypt(str(token).encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, TypeError):
        return ""


def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _b32decode(secret: str) -> bytes:
    normalized = re.sub(r"[^A-Z2-7]", "", secret.upper())
    padding = "=" * ((8 - len(normalized) % 8) % 8)
    return base64.b32decode(normalized + padding)


def totp_code(secret: str, step_index: int, digits: int = TOTP_DIGITS) -> str:
    digest = hmac.new(_b32decode(secret), struct.pack(">Q", step_index), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(binary % (10**digits)).zfill(digits)


def current_step(now: float | None = None) -> int:
    return int((time.time() if now is None else now) // TOTP_STEP)


def match_totp(secret: str, code: str, last_used_step: int | None = None, now: float | None = None) -> int | None:
    """Return the matching time step, or None. Codes at or before the last used step are rejected."""
    candidate_code = re.sub(r"\s+", "", str(code or ""))
    if not secret or not re.fullmatch(r"\d{6}", candidate_code):
        return None
    step = current_step(now)
    floor = int(last_used_step) if last_used_step is not None else None
    for delta in range(-TOTP_DRIFT_STEPS, TOTP_DRIFT_STEPS + 1):
        candidate = step + delta
        if floor is not None and candidate <= floor:
            continue
        if hmac.compare_digest(totp_code(secret, candidate), candidate_code):
            return candidate
    return None


def otpauth_uri(secret: str, account_name: str, issuer: str | None = None) -> str:
    issuer = issuer or settings.totp_issuer
    label = quote(f"{issuer}:{account_name}", safe="")
    query = urlencode(
        {
            "secret": secret,
            "issuer": issuer,
            "algorithm": "SHA1",
            "digits": TOTP_DIGITS,
            "period": TOTP_STEP,
        }
    )
    return f"otpauth://totp/{label}?{query}"


def qr_data_uri(uri: str) -> str:
    buffer = io.BytesIO()
    segno.make(uri, error="m").save(buffer, kind="svg", scale=5, border=2, xmldecl=False, dark="#06122b", light="#ffffff")
    return "data:image/svg+xml;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def generate_recovery_codes(count: int = RECOVERY_CODE_COUNT) -> list[str]:
    codes = []
    for _ in range(count):
        raw = "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(8))
        codes.append(f"{raw[:4]}-{raw[4:]}")
    return codes


def normalize_recovery_code(code: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(code or "").upper())


def hash_recovery_code(code: str) -> str:
    normalized = normalize_recovery_code(code)
    digest = hmac.new(
        ("fx-recovery-v1:" + _key_material()).encode("utf-8"),
        normalized.encode("utf-8"),
        hashlib.sha256,
    )
    return digest.hexdigest()


def looks_like_recovery_code(code: str) -> bool:
    return len(normalize_recovery_code(code)) >= 8 and bool(re.search(r"[A-Za-z]", str(code or "")))
