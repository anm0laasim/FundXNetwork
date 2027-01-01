import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

from .config import settings
from .utils import api_error

BLOB_API_VERSION = "12"


def _use_blob() -> bool:
    if settings.storage_backend == "blob":
        return bool(settings.blob_token)
    if settings.storage_backend == "local":
        return False
    return bool(settings.blob_token)


def _blob_store_key(key: str, data: bytes, content_type: str) -> dict[str, Any]:
    import httpx

    response = httpx.put(
        "https://blob.vercel-storage.com/",
        params={"pathname": key},
        content=data,
        headers={
            "authorization": f"Bearer {settings.blob_token}",
            "x-api-version": BLOB_API_VERSION,
            "x-vercel-blob-access": "private",
            "x-content-type": content_type,
            "x-add-random-suffix": "0",
            "x-allow-overwrite": "0",
        },
        timeout=30,
    )
    if response.status_code >= 400:
        raise RuntimeError(f"Vercel Blob upload failed ({response.status_code}): {response.text[:200]}")
    payload = response.json()
    return {"provider": "blob", "key": payload.get("pathname") or key}


def _blob_read(key: str) -> bytes:
    import httpx

    parts = settings.blob_token.split("_")
    store_id = parts[3] if len(parts) > 3 else ""
    if not store_id:
        api_error(404, "PROOF_NOT_FOUND", "Payment proof not found.")
    url = f"https://{store_id}.private.blob.vercel-storage.com/{quote(key)}"
    response = httpx.get(url, headers={"authorization": f"Bearer {settings.blob_token}"}, timeout=30)
    if response.status_code == 404:
        api_error(404, "PROOF_NOT_FOUND", "Payment proof not found.")
    if response.status_code >= 400:
        raise RuntimeError(f"Vercel Blob download failed ({response.status_code})")
    return response.content

ALLOWED_TYPES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
}

MAX_FILENAME = 120


def _sniff_matches(content_type: str, data: bytes) -> bool:
    if content_type == "image/png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if content_type == "image/jpeg":
        return data.startswith(b"\xff\xd8\xff")
    if content_type == "image/webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    if content_type == "application/pdf":
        return data.startswith(b"%PDF-")
    return False


def _sanitize_name(name: str) -> str:
    base = os.path.basename(name or "proof").strip() or "proof"
    allowed = "".join(c for c in base if c.isalnum() or c in "._- ")
    return allowed[:MAX_FILENAME] or "proof"


def validate_proof(content_type: str | None, data: bytes) -> str:
    ctype = (content_type or "").lower().split(";")[0].strip()
    if ctype not in ALLOWED_TYPES:
        api_error(422, "INVALID_FILE_TYPE", "Upload a PNG, JPG, WEBP image or a PDF file.", {"proof": "Unsupported file type"})
    if len(data) == 0:
        api_error(422, "EMPTY_FILE", "The uploaded file is empty.", {"proof": "File is empty"})
    if len(data) > settings.max_upload_bytes:
        api_error(
            413,
            "FILE_TOO_LARGE",
            f"The file must be {settings.max_upload_mb} MB or smaller.",
            {"proof": f"Maximum size is {settings.max_upload_mb} MB"},
        )
    if not _sniff_matches(ctype, data):
        api_error(422, "INVALID_FILE_CONTENT", "The file contents do not match its type.", {"proof": "Invalid file contents"})
    return ctype


def _s3_client():
    import boto3

    return boto3.client("s3")


def save_proof(data: bytes, content_type: str, original_name: str) -> dict[str, Any]:
    ctype = validate_proof(content_type, data)
    ext = ALLOWED_TYPES[ctype]
    now = datetime.now(timezone.utc)
    key = f"{now:%Y/%m}/{uuid.uuid4().hex}{ext}"
    meta = {
        "provider": "local",
        "key": key,
        "content_type": ctype,
        "size": len(data),
        "filename": _sanitize_name(original_name),
    }
    if _use_blob():
        meta.update(_blob_store_key(key, data, ctype))
        return meta

    if settings.s3_bucket:
        client = _s3_client()
        s3_key = f"{settings.s3_prefix}/{key}" if settings.s3_prefix else key
        client.put_object(
            Bucket=settings.s3_bucket,
            Key=s3_key,
            Body=data,
            ContentType=ctype,
            ServerSideEncryption="AES256",
        )
        meta.update({"provider": "s3", "key": s3_key})
        return meta

    target_dir = Path(settings.upload_dir) / "proofs" / f"{now:%Y}" / f"{now:%m}"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"{uuid.uuid4().hex}{ext}"
    target.write_bytes(data)
    meta["key"] = str(target.relative_to(Path(settings.upload_dir)))
    return meta


def read_proof(proof: dict[str, Any]) -> bytes:
    if not proof or not proof.get("key"):
        api_error(404, "PROOF_NOT_FOUND", "Payment proof not found.")
    if proof.get("provider") == "blob":
        return _blob_read(proof["key"])
    if proof.get("provider") == "s3":
        client = _s3_client()
        obj = client.get_object(Bucket=settings.s3_bucket, Key=proof["key"])
        return obj["Body"].read()
    base = Path(settings.upload_dir).resolve()
    target = (base / proof["key"]).resolve()
    if base not in target.parents and target != base:
        api_error(404, "PROOF_NOT_FOUND", "Payment proof not found.")
    if not target.exists():
        api_error(404, "PROOF_NOT_FOUND", "Payment proof not found.")
    return target.read_bytes()
