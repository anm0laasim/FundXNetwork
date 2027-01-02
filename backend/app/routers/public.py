from typing import Any

from bson import ObjectId
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, EmailStr, Field

from ..db import db
from ..email_service import notify_admins, send_email
from ..security import (
    REALM_ADMIN,
    REALM_CLIENT,
    get_current_user,
    is_admin,
    is_owner,
    optional_user,
    require_owner,
    try_get_current_user,
    user_public,
)
from ..serializers import (
    cycle_public,
    giveaway_public,
    package_public,
    payment_public,
    round_public,
)
from ..services import package_cycle_summary
from ..storage import read_proof
from ..utils import api_error, clean_str, parse_oid, utcnow

router = APIRouter(tags=["public"])


class ContactIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=80)
    email: EmailStr
    subject: str = Field(min_length=2, max_length=120)
    message: str = Field(min_length=5, max_length=2000)


@router.get("/packages")
def list_packages() -> dict[str, Any]:
    packages = list(db.packages.find({"status": "active"}).sort("price_cents", 1))
    return {"items": [package_cycle_summary(p) for p in packages]}


@router.get("/packages/{package_id}")
def get_package(package_id: str) -> dict[str, Any]:
    package = db.packages.find_one({"_id": parse_oid(package_id, "package_id"), "status": "active"})
    if not package:
        api_error(404, "PACKAGE_NOT_FOUND", "Package not found.")
    return package_cycle_summary(package)


@router.get("/public/site")
def public_site() -> dict[str, Any]:
    public_setting_keys = {
        "site_title",
        "support_email",
        "discord_url",
        "announcement",
        "homepage_hero_title",
        "footer_note",
        "support_hours",
    }
    settings_docs = {
        doc["_id"]: doc.get("value", "")
        for doc in db.settings.find({"_id": {"$in": sorted(public_setting_keys)}})
    }
    verified_users = list(
        db.users.find({"role": "user", "is_verified": True, "status": "active"}, {"country": 1})
    )
    countries = {
        str(u.get("country", "")).strip()
        for u in verified_users
        if str(u.get("country", "")).strip()
    }
    active_packages = list(db.packages.find({"status": "active"}))
    package_values = {p["_id"]: int(p.get("opportunity_value") or 0) for p in active_packages}
    allocated = list(
        db.account_allocations.find({"status": {"$in": ["account_assigned", "completed"]}}, {"package_id": 1})
    )
    stats = {
        "members": len(verified_users),
        "cycles_completed": db.cycles.count_documents({"status": "completed"}),
        "winners": db.cycle_participants.count_documents({"result": "won"})
        + db.giveaway_participants.count_documents({"is_winner": True}),
        "accounts_allocated": len(allocated),
        "traders": len(verified_users),
        "countries": len(countries),
        "rewards_allocated": sum(package_values.get(a.get("package_id"), 0) for a in allocated),
        "opportunity_pool": sum(package_values.values()),
    }
    return {"settings": settings_docs, "stats": stats}


@router.get("/public/reviews")
def public_reviews() -> dict[str, Any]:
    items = list(db.reviews.find({"status": "published"}).sort("created_at", -1).limit(24))
    out = []
    for r in items:
        try:
            rating = max(1, min(5, int(r.get("rating") or 0)))
        except (TypeError, ValueError):
            rating = 0
        out.append(
            {
                "id": str(r["_id"]),
                "name": str(r.get("name", "")),
                "country": str(r.get("country", "")),
                "rating": rating,
                "title": str(r.get("title", "")),
                "body": str(r.get("body") or r.get("message") or ""),
                "package": str(r.get("package", "")),
                "created_at": r.get("created_at"),
            }
        )
    return {"items": out}


@router.get("/public/faqs")
def public_faqs() -> dict[str, Any]:
    items = list(db.faqs.find({"status": "published"}).sort([("order", 1), ("created_at", 1)]))
    return {"items": [{"id": str(f["_id"]), "category": f.get("category", ""), "question": f.get("question", ""), "answer": f.get("answer", "")} for f in items]}


@router.get("/public/partner-firms")
def public_firms() -> dict[str, Any]:
    items = list(db.partner_firms.find({"status": "enabled"}).sort("name", 1))
    return {
        "items": [
            {
                "id": str(f["_id"]),
                "name": f.get("name", ""),
                "sizes": f.get("sizes", ""),
                "code": f.get("code", ""),
                "logo_url": f.get("logo_url", ""),
                "website_url": f.get("website_url", ""),
                "offers": f.get("offers", ""),
                "account_types": f.get("account_types", []),
            }
            for f in items
        ]
    }


@router.get("/public/account-types")
def public_account_types() -> dict[str, Any]:
    items = list(db.account_types.find({"status": "enabled"}).sort("name", 1))
    return {"items": [{"id": str(a["_id"]), "name": a.get("name", ""), "description": a.get("description", "")} for a in items]}


@router.get("/public/payment-methods")
def public_payment_methods() -> dict[str, Any]:
    items = list(db.payment_methods.find({"status": "enabled"}).sort("created_at", 1))
    return {"items": [{"id": str(m["_id"]), "name": m.get("name", ""), "instructions": m.get("instructions", ""), "wallet_address": m.get("wallet_address", ""), "network": m.get("network", "")} for m in items]}


@router.get("/public/results")
def public_results() -> dict[str, Any]:
    winners = []
    cycle_docs = {c["_id"]: c for c in db.cycles.find({"status": "completed"})}
    packages = {p["_id"]: p for p in db.packages.find({})}
    for p in db.cycle_participants.find({"result": "won"}).sort("completed_at", -1):
        cycle = cycle_docs.get(p["cycle_id"])
        pkg = packages.get(p["package_id"])
        allocation = db.account_allocations.find_one({"user_id": p["user_id"], "package_id": p["package_id"]})
        assigned = bool(allocation and allocation.get("account_provider"))
        winners.append(
            {
                "id": str(p["_id"]),
                "type": "cycle",
                "winner_name": p.get("user_name", ""),
                "package_name": (pkg or {}).get("name", p.get("package_name", "")),
                "source": f"{(cycle or {}).get('name', p.get('cycle_name', ''))} • {(pkg or {}).get('name', '')}",
                "firm": (allocation or {}).get("account_provider") or "Pending assignment",
                "value": f"${(pkg or {}).get('opportunity_label', '')}",
                "date": p.get("completed_at"),
                "status": "Account assigned" if assigned else "Pending allocation",
            }
        )
    for g in db.giveaways.find({"status": "published"}):
        for p in db.giveaway_participants.find({"giveaway_id": g["_id"], "is_winner": True}):
            winners.append(
                {
                    "id": str(p["_id"]),
                    "type": "giveaway",
                    "winner_name": p.get("user_name", ""),
                    "package_name": g.get("name", ""),
                    "source": f"Giveaway • {g.get('name', '')}",
                    "firm": p.get("prize_allocated") or "Prize allocated",
                    "value": g.get("prize_details", ""),
                    "date": g.get("published_at") or p.get("updated_at"),
                    "status": "Winner announced",
                }
            )
    winners.sort(key=lambda w: w.get("date") or utcnow(), reverse=True)
    return {"items": winners}


@router.get("/giveaways")
def public_giveaways(request: Request) -> dict[str, Any]:
    user = optional_user(request)
    now = utcnow()
    docs = list(db.giveaways.find({"status": {"$in": ["active", "upcoming", "closed", "published"]}}).sort("created_at", -1))
    items = []
    loyalty_doc = db.loyalty.find_one({"user_id": user["_id"]}) if user else None
    for g in docs:
        payload = giveaway_public(g, now)
        payload["participants_count"] = db.giveaway_participants.count_documents({"giveaway_id": g["_id"]})
        winners = list(db.giveaway_participants.find({"giveaway_id": g["_id"], "is_winner": True}))
        payload["winners"] = [
            {"id": str(w["_id"]), "name": w.get("user_name", ""), "prize": w.get("prize_allocated", "")}
            for w in winners
        ] if payload["status"] in ("closed", "published") else []
        participation = db.giveaway_participants.find_one({"giveaway_id": g["_id"], "user_id": user["_id"]}) if user else None
        payload["participation"] = (
            {
                "id": str(participation["_id"]),
                "status": participation.get("status", "joined"),
                "eligibility_verified": bool(participation.get("eligibility_verified")),
                "is_winner": bool(participation.get("is_winner")),
                "prize_allocated": participation.get("prize_allocated", ""),
                "admin_approved": bool(participation.get("admin_approved")),
                "joined_at": participation.get("joined_at"),
            }
            if participation
            else None
        )
        if g.get("type") == "third_cycle_loyalty":
            qualifying = int((loyalty_doc or {}).get("qualifying_cycles_count", 0))
            eligible = bool((loyalty_doc or {}).get("third_cycle_eligible"))
            payload["eligibility"] = {
                "eligible": eligible,
                "qualifying_cycles": qualifying,
                "required_cycles": 3,
                "reason": "You're eligible through the third-cycle loyalty program."
                if eligible
                else f"Complete three qualifying cycles to unlock this giveaway ({qualifying}/3 completed).",
            }
        else:
            payload["eligibility"] = {
                "eligible": bool(user and user.get("is_verified")),
                "qualifying_cycles": (loyalty_doc or {}).get("qualifying_cycles_count", 0),
                "required_cycles": 0,
                "reason": "Open to all verified FundX Network members."
                if user and user.get("is_verified")
                else "Sign in with a verified account to enter.",
            }
        items.append(payload)
    return {"items": items}


@router.post("/contact")
def contact(payload: ContactIn) -> dict[str, Any]:
    now = utcnow()
    name = clean_str(payload.full_name, 80)
    subject = clean_str(payload.subject, 120)
    message = clean_str(payload.message, 2000)
    db.contact_messages.insert_one(
        {
            "full_name": name,
            "email": str(payload.email).lower(),
            "subject": subject,
            "message": message,
            "status": "new",
            "created_at": now,
        }
    )
    support_email = db.settings.find_one({"_id": "support_email"})
    notify_admins("contact", "New support message", f"{name} ({payload.email}): {subject}", None)
    send_email(
        str(payload.email),
        "We received your message — FundX Network",
        "contact_message",
        "Thanks for reaching out",
        "Our support team has received your message and will reply within 24 hours.",
        details=[("Subject", subject), ("Reply to", support_email.get("value", "") if support_email else "")],
    )
    return {"message": "Your message has been sent. Our support team will reply within 24 hours."}


@router.get("/files/proofs/{payment_id}")
def get_proof(payment_id: str, request: Request) -> Response:
    admin = try_get_current_user(request, REALM_ADMIN)
    if admin and is_admin(admin):
        if not is_owner(admin):
            require_owner(request)
        user = admin
    else:
        user = get_current_user(request, REALM_CLIENT)
    payment = db.payments.find_one({"_id": parse_oid(payment_id, "payment_id")})
    if not payment or not payment.get("proof"):
        api_error(404, "PROOF_NOT_FOUND", "Payment proof not found.")
    if not is_admin(user) and payment.get("user_id") != user["_id"]:
        api_error(404, "PROOF_NOT_FOUND", "Payment proof not found.")
    data = read_proof(payment["proof"])
    content_type = payment["proof"].get("content_type", "application/octet-stream")
    filename = payment["proof"].get("filename", "proof")
    return Response(
        content=data,
        media_type=content_type,
        headers={
            "Content-Disposition": f'inline; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
