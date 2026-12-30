import secrets
from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def to_iso(value: Any) -> Any:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    return value


def serialize(value: Any) -> Any:
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        return to_iso(value)
    if isinstance(value, dict):
        return {k: serialize(v) for k, v in value.items() if k != "password_hash"}
    if isinstance(value, (list, tuple)):
        return [serialize(v) for v in value]
    return value


def api_error(status_code: int, code: str, message: str, fields: dict[str, str] | None = None) -> None:
    raise HTTPException(status_code=status_code, detail={"code": code, "message": message, "fields": fields or {}})


def parse_oid(value: str, field: str = "id") -> ObjectId:
    try:
        return ObjectId(str(value))
    except (InvalidId, TypeError):
        api_error(400, "INVALID_ID", f"Invalid {field}.", {field: "Invalid identifier"})
        raise  # pragma: no cover


def parse_dt(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        try:
            dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError:
            api_error(422, "VALIDATION_ERROR", "Invalid date value.", {"date": "Use an ISO date"})
            raise
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def new_reference(prefix: str = "FX") -> str:
    return f"{prefix}-{secrets.randbelow(900000) + 100000}"


def clean_str(value: Any, max_len: int = 200) -> str:
    return str(value or "").strip()[:max_len]


def csv_safe(value: Any) -> str:
    text = "" if value is None else str(value)
    if text[:1] in ("=", "+", "-", "@"):
        text = "'" + text
    return '"' + text.replace('"', '""') + '"'
