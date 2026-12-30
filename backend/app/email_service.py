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


def _deliver(to: str, subject: str, html_body: str) -> tuple[str, str | None, str | None]:
    """Return (status, provider_id, error)."""
    if settings.email_dev_mode or not settings.resend_api_key:
        # Development outbox: keep a local copy so developers can open verification
        # and reset links without a real mail provider. Never used in production.
        try:
            outbox_dir = Path(settings.upload_dir) / "dev-outbox"
            outbox_dir.mkdir(parents=True, exist_ok=True)
            with open(outbox_dir / "emails.jsonl", "a", encoding="utf-8") as fh:
                fh.write(json.dumps({"to": to, "subject": subject, "html": html_body}) + "\n")
        except OSError:
            pass
        log.info("[email:dev] to=%s subject=%s", to, subject)
        return "logged", None, None
    try:
        response = httpx.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {settings.resend_api_key}", "Content-Type": "application/json"},
            json={"from": settings.email_from_address, "to": [to], "subject": subject, "html": html_body},
            timeout=12.0,
        )
        if response.status_code >= 400:
            error = response.text[:400]
            log.warning("Resend delivery failed (%s): %s", response.status_code, error)
            return "failed", None, error
        data = response.json()
        return "sent", data.get("id"), None
    except Exception as exc:  # pragma: no cover - network dependent
        log.warning("Resend delivery error: %s", exc)
        return "failed", None, str(exc)[:400]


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
    return {"id": str(result.inserted_id), "status": status, "error": error}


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
