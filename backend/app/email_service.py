import html
import json
import logging
from pathlib import Path
from typing import Any

import httpx
from bson import ObjectId

from .config import settings
from .db import db
from .utils import utcnow

log = logging.getLogger("fundx.email")

BRAND_BLUE = "#1aa3ff"
BRAND_NAVY = "#06122b"
BRAND_BG = "#040b18"


def render_email(
    title: str,
    intro: str,
    cta_label: str | None = None,
    cta_url: str | None = None,
    details: list[tuple[str, str]] | None = None,
    footnote: str | None = None,
) -> str:
    rows = "".join(
        f'<tr><td style="padding:6px 0;color:#9cc7ee;font-size:13px;">{html.escape(k)}</td>'
        f'<td style="padding:6px 0;color:#ffffff;font-size:13px;text-align:right;font-weight:600;">{html.escape(v)}</td></tr>'
        for k, v in (details or [])
    )
    button = ""
    if cta_label and cta_url:
        button = (
            f'<p style="margin:26px 0;"><a href="{html.escape(cta_url)}" '
            f'style="display:inline-block;background:{BRAND_BLUE};color:#04122e;text-decoration:none;'
            f'font-weight:700;padding:12px 22px;border-radius:10px;">{html.escape(cta_label)}</a></p>'
        )
    note = f'<p style="color:#6b8fbd;font-size:12px;margin-top:22px;">{html.escape(footnote)}</p>' if footnote else ""
    return f"""<!doctype html>
<html><body style="margin:0;padding:0;background:{BRAND_BG};font-family:'Segoe UI',Arial,sans-serif;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{BRAND_BG};padding:28px 12px;">
<tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:{BRAND_NAVY};border:1px solid #12408a;border-radius:16px;overflow:hidden;">
<tr><td style="padding:22px 28px;background:linear-gradient(135deg,#0a2a66,{BRAND_NAVY});border-bottom:2px solid {BRAND_BLUE};">
<span style="color:#ffffff;font-size:20px;font-weight:800;letter-spacing:.5px;">FundX <span style="color:{BRAND_BLUE};">Network</span></span>
</td></tr>
<tr><td style="padding:28px;">
<h1 style="margin:0 0 12px;color:#ffffff;font-size:22px;">{html.escape(title)}</h1>
<p style="margin:0;color:#cfe6ff;font-size:15px;line-height:1.6;">{html.escape(intro)}</p>
{f'<table role="presentation" width="100%" style="margin-top:18px;border-top:1px solid #12408a;">{rows}</table>' if rows else ""}
{button}
{note}
</td></tr>
<tr><td style="padding:18px 28px;border-top:1px solid #12408a;color:#6b8fbd;font-size:12px;line-height:1.5;">
You are receiving this email because you have an account on FundX Network.<br/>
Need help? Contact <a href="mailto:{settings.support_email}" style="color:{BRAND_BLUE};">{settings.support_email}</a>.
</td></tr>
</table>
<p style="color:#476b98;font-size:11px;margin-top:16px;">&copy; FundX Network. Participation involves risk; nothing guarantees winnings or trading results.</p>
</td></tr></table></body></html>"""


def _resend_error(response: httpx.Response) -> str:
    try:
        data = response.json()
        if isinstance(data, dict):
            message = str(data.get("message") or data.get("error") or "").strip()
            if message:
                return message[:400]
    except ValueError:
        pass
    return (response.text or f"HTTP {response.status_code}").strip()[:400]


def _deliver(to: str, subject: str, html_body: str) -> tuple[str, str | None, str | None]:
    """Return (status, provider_id, error).

    "sent" is only returned after Resend accepts the message. "logged" is the
    explicit development outbox used when EMAIL_DEV_MODE=true. Any missing
    configuration or provider rejection returns "failed" with a reason.
    """
    if settings.email_dev_mode:
        # Development outbox: keep a local copy so developers can open verification
        # and reset links without a real mail provider. Never used in production.
        try:
            outbox_dir = Path(settings.upload_dir) / "dev-outbox"
            outbox_dir.mkdir(parents=True, exist_ok=True)
            with open(outbox_dir / "emails.jsonl", "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"to": to, "subject": subject, "html": html_body}) + "\n")
        except OSError as exc:
            log.error("Dev outbox write failed: %s", exc)
            return "failed", None, "Development email outbox is not writable."
        log.info("[email:dev] to=%s subject=%s", to, subject)
        return "logged", None, None
    if not settings.resend_api_key:
        error = "Email service is not configured (RESEND_API_KEY is missing)."
        log.error("Resend not configured: %s", error)
        return "failed", None, error

    payload = {"from": settings.email_from_address, "to": [to], "subject": subject, "html": html_body}
    headers = {"Authorization": f"Bearer {settings.resend_api_key}", "Content-Type": "application/json"}
    last_error = "Email provider did not respond."
    for attempt in (1, 2):
        try:
            response = httpx.post("https://api.resend.com/emails", headers=headers, json=payload, timeout=12.0)
        except Exception as exc:  # pragma: no cover - network dependent
            last_error = f"Email provider request failed: {exc}"[:400]
            log.warning("Resend request error (attempt %s) to=%s: %s", attempt, to, exc)
            if attempt == 1:
                continue
            return "failed", None, last_error
        if response.status_code >= 500:
            last_error = _resend_error(response)
            log.warning("Resend server error (%s, attempt %s) to=%s: %s", response.status_code, attempt, to, last_error)
            if attempt == 1:
                continue
            return "failed", None, last_error
        if response.status_code >= 400:
            error = _resend_error(response)
            log.warning("Resend rejected email (%s) to=%s from=%s: %s", response.status_code, to, settings.email_from_address, error)
            return "failed", None, error
        try:
            data = response.json()
        except ValueError:
            data = {}
        provider_id = str((data or {}).get("id") or "").strip() or None
        if not provider_id:
            log.warning("Resend accepted request without an id to=%s", to)
        log.info("Resend accepted email to=%s id=%s subject=%s", to, provider_id, subject)
        return "sent", provider_id, None
    return "failed", None, last_error


def email_delivery_ok(result: dict[str, Any] | None) -> bool:
    return bool(result) and result.get("status") in {"sent", "logged"}


def email_config_status() -> dict[str, Any]:
    """Sanitized email configuration summary for admin diagnostics."""
    from_addr = settings.email_from_address
    sender_domain = from_addr.rsplit("@", 1)[-1].rstrip(">").strip() if "@" in from_addr else ""
    return {
        "mode": settings.email_delivery_mode,
        "dev_mode": settings.email_dev_mode,
        "api_key_configured": bool(settings.resend_api_key),
        "from_address": from_addr,
        "sender_domain": sender_domain,
        "frontend_url": settings.frontend_url,
        "support_email": settings.support_email,
    }


_domain_cache: dict[str, Any] = {"at": 0.0, "data": None}


def resend_domain_status(force: bool = False) -> dict[str, Any]:
    """Fetch Resend domain verification details (DNS records needed for delivery)."""
    import time

    if not force and _domain_cache["data"] is not None and time.time() - _domain_cache["at"] < 60:
        return _domain_cache["data"]
    if settings.email_dev_mode or not settings.resend_api_key:
        return {"available": False, "reason": "Resend is not active in the current mode.", "domains": []}
    try:
        response = httpx.get(
            "https://api.resend.com/domains",
            headers={"Authorization": f"Bearer {settings.resend_api_key}"},
            timeout=10.0,
        )
        if response.status_code >= 400:
            return {"available": False, "reason": _resend_error(response), "domains": []}
        items = response.json().get("data") or []
        domains = []
        for d in items:
            records = d.get("records") or []
            if not records and d.get("id"):
                # The list endpoint omits DNS records; the detail endpoint includes them.
                try:
                    detail = httpx.get(
                        f"https://api.resend.com/domains/{d.get('id')}",
                        headers={"Authorization": f"Bearer {settings.resend_api_key}"},
                        timeout=10.0,
                    )
                    if detail.status_code < 400:
                        detail_data = detail.json()
                        records = detail_data.get("records") or []
                        d = {**d, **{k: detail_data[k] for k in ("status",) if k in detail_data}}
                except Exception:
                    records = []
            domains.append(
                {
                    "id": d.get("id"),
                    "name": d.get("name"),
                    "status": d.get("status"),
                    "records": [
                        {
                            "record": r.get("record"),
                            "name": r.get("name"),
                            "type": r.get("type"),
                            "value": r.get("value"),
                            "status": r.get("status"),
                        }
                        for r in records
                    ],
                }
            )
        data = {"available": True, "reason": None, "domains": domains}
    except Exception as exc:  # pragma: no cover - network dependent
        data = {"available": False, "reason": f"Could not reach Resend: {exc}"[:300], "domains": []}
    _domain_cache.update({"at": time.time(), "data": data})
    return data


def send_email(
    to: str,
    subject: str,
    category: str,
    title: str,
    intro: str,
    cta_label: str | None = None,
    cta_url: str | None = None,
    details: list[tuple[str, str]] | None = None,
    footnote: str | None = None,
    user_id: ObjectId | None = None,
    audience: str = "user",
    plain: str | None = None,
) -> dict[str, Any]:
    body_html = render_email(title, intro, cta_label, cta_url, details, footnote)
    now = utcnow()
    notification = {
        "audience": audience,
        "user_id": user_id,
        "to": to,
        "category": category,
        "title": subject,
        "body": plain or intro,
        "type": "email",
        "email_status": "pending",
        "email_error": None,
        "provider_id": None,
        "status": "pending",
        "read_at": None,
        "created_at": now,
        "updated_at": now,
    }
    result = db.notifications.insert_one(notification)
    status, provider_id, error = _deliver(to, subject, body_html)
    db.notifications.update_one(
        {"_id": result.inserted_id},
        {"$set": {"email_status": status, "status": status, "provider_id": provider_id, "email_error": error, "updated_at": utcnow()}},
    )
    log.info("email delivery to=%s category=%s status=%s provider_id=%s", to, category, status, provider_id)
    return {
        "id": str(result.inserted_id),
        "status": status,
        "error": error,
        "delivered": status in {"sent", "logged"},
        "provider_id": provider_id,
    }


def add_in_app(user_id: ObjectId, category: str, title: str, body: str, link: str | None = None) -> None:
    now = utcnow()
    db.notifications.insert_one(
        {
            "audience": "user",
            "user_id": user_id,
            "to": None,
            "category": category,
            "title": title,
            "body": body,
            "link": link,
            "type": "in_app",
            "email_status": None,
            "status": "unread",
            "read_at": None,
            "created_at": now,
            "updated_at": now,
        }
    )


def notify_admins(category: str, title: str, body: str, link: str | None = None) -> None:
    now = utcnow()
    db.notifications.insert_one(
        {
            "audience": "admin",
            "user_id": None,
            "to": None,
            "category": category,
            "title": title,
            "body": body,
            "link": link,
            "type": "in_app",
            "email_status": None,
            "status": "unread",
            "read_at": None,
            "created_at": now,
            "updated_at": now,
        }
    )
