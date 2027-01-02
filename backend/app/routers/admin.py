import io
import re
from datetime import timedelta
from typing import Any

from bson import ObjectId
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, EmailStr, Field

from ..db import db, get_current_cycle
from ..email_service import add_in_app, email_config_status, email_delivery_summary, notify_admins, resend_domain_status, send_email
from ..security import (
    hash_password,
    normalize_email,
    require_admin,
    require_owner,
    revoke_all_sessions,
    validate_password,
)
from ..serializers import (
    allocation_public,
    cycle_public,
    giveaway_effective_status,
    giveaway_public,
    interest_public,
    notification_public,
    package_public,
    participant_public,
    payment_public,
    round_public,
)
from ..services import (
    complete_cycle,
    ensure_round_progress,
    frontend_link,
    log_admin,
    notify_cycle_activation,
    package_cycle_summary,
)
from ..utils import api_error, clean_str, csv_safe, parse_dt, parse_oid, serialize, utcnow

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_owner)])

CONTENT_KINDS: dict[str, dict[str, Any]] = {
    "faqs": {
        "collection": "faqs",
        "fields": {"category": str, "question": str, "answer": str, "order": int, "status": str},
        "required": ["question", "answer"],
        "sort": [("order", 1), ("created_at", 1)],
    },
    "partner_firms": {
        "collection": "partner_firms",
        "fields": {"name": str, "account_types": list, "sizes": str, "code": str, "logo_url": str, "website_url": str, "offers": str, "status": str},
        "required": ["name"],
        "sort": [("name", 1)],
    },
    "payment_methods": {
        "collection": "payment_methods",
        "fields": {"name": str, "instructions": str, "wallet_address": str, "network": str, "status": str},
        "required": ["name"],
        "sort": [("created_at", 1)],
    },
    "account_types": {
        "collection": "account_types",
        "fields": {"name": str, "description": str, "status": str},
        "required": ["name"],
        "sort": [("name", 1)],
    },
}


def _content_conf(kind: str) -> dict[str, Any]:
    conf = CONTENT_KINDS.get(kind)
    if not conf:
        api_error(404, "UNKNOWN_CONTENT", "Unknown content type.")
    return conf


def _clean_content(kind: str, raw: dict[str, Any], partial: bool = False) -> dict[str, Any]:
    conf = _content_conf(kind)
    out: dict[str, Any] = {}
    for field, ftype in conf["fields"].items():
        if field not in raw:
            continue
        value = raw[field]
        if ftype is str:
            out[field] = clean_str(value, 2000 if field in ("answer", "instructions", "description", "offers") else 200)
        elif ftype is int:
            try:
                out[field] = int(value)
            except (TypeError, ValueError):
                api_error(422, "VALIDATION_ERROR", f"{field} must be a number.", {field: "Must be a number"})
        elif ftype is list:
            out[field] = [clean_str(v, 80) for v in (value or []) if clean_str(v, 80)][:20]
    if not partial:
        for field in conf["required"]:
            if not out.get(field):
                api_error(422, "VALIDATION_ERROR", f"{field} is required.", {field: "Required"})
    if kind == "faqs":
        out.setdefault("status", "published")
    elif kind in ("partner_firms", "payment_methods", "account_types"):
        out.setdefault("status", "enabled")
    if "status" in out and out["status"] not in ("published", "hidden", "enabled", "disabled"):
        out["status"] = "published" if kind == "faqs" else "enabled"
    return out


# ---------------------------------------------------------------- overview


@router.get("/overview")
def overview(request: Request) -> dict[str, Any]:
    require_admin(request)
    now = utcnow()
    week_ago = now - timedelta(days=7)
    packages = list(db.packages.find({}).sort("price_cents", 1))
    summaries = [package_cycle_summary(p) for p in packages]

    allocations = list(db.account_allocations.find({}))
    loyalty_docs = list(db.loyalty.find({}))
    progress_docs = list(db.round_progress.find({}))

    pending = [payment_public(p) for p in db.payments.find({"status": {"$in": ["pending", "under_review"]}}).sort("created_at", 1).limit(5)]
    recent_users = [
        {"id": str(u["_id"]), "full_name": u.get("full_name", ""), "email": u.get("email", ""), "is_verified": bool(u.get("is_verified")), "created_at": u.get("created_at")}
        for u in db.users.find({"role": "user"}).sort("created_at", -1).limit(5)
    ]
    recent_activity = [
        {
            "id": str(a["_id"]),
            "admin_name": a.get("admin_name", ""),
            "action": a.get("action", ""),
            "target_type": a.get("target_type", ""),
            "target_id": a.get("target_id", ""),
            "details": a.get("details", ""),
            "status": a.get("status", "success"),
            "created_at": a.get("created_at"),
        }
        for a in db.admin_activity_logs.find({}).sort("created_at", -1).limit(8)
    ]

    return {
        "users": {
            "total": db.users.count_documents({"role": "user"}),
            "verified": db.users.count_documents({"role": "user", "is_verified": True}),
            "active": db.users.count_documents({"role": "user", "status": "active"}),
            "suspended": db.users.count_documents({"role": "user", "status": "suspended"}),
            "new_7d": db.users.count_documents({"role": "user", "created_at": {"$gte": week_ago}}),
        },
        "interests": {
            "total_active": db.package_interests.count_documents({"active": True}),
            "by_package": summaries,
        },
        "payments": {
            "pending": db.payments.count_documents({"status": "pending"}),
            "under_review": db.payments.count_documents({"status": "under_review"}),
            "approved": db.payments.count_documents({"status": "approved"}),
            "rejected": db.payments.count_documents({"status": "rejected"}),
            "approved_volume": sum(int(p.get("amount_cents", 0)) for p in db.payments.find({"status": "approved"})) / 100,
        },
        "cycles": {
            "active": db.cycles.count_documents({"status": "active"}),
            "upcoming": db.cycles.count_documents({"status": "upcoming"}),
            "completed": db.cycles.count_documents({"status": "completed"}),
        },
        "participants": {
            "confirmed": db.cycle_participants.count_documents({"status": "confirmed"}),
            "completed": db.cycle_participants.count_documents({"status": "completed"}),
        },
        "loyalty": {
            "in_progress": len([p for p in progress_docs if p.get("status") == "in_progress"]),
            "approaching": len([p for p in progress_docs if p.get("status") == "in_progress" and int(p.get("eligible_rounds", 0)) >= 3]),
            "eligible": len([a for a in allocations if a.get("status") == "eligible"]),
            "under_admin_review": len([a for a in allocations if a.get("status") == "under_admin_review"]),
            "approved": len([a for a in allocations if a.get("status") == "approved"]),
            "account_assigned": len([a for a in allocations if a.get("status") == "account_assigned"]),
            "completed": len([a for a in allocations if a.get("status") == "completed"]),
            "third_cycle_eligible": len([l for l in loyalty_docs if l.get("third_cycle_eligible")]),
        },
        "giveaways": {
            "active": db.giveaways.count_documents({"status": {"$in": ["active", "upcoming"]}}),
            "participants": db.giveaway_participants.count_documents({}),
            "winners": db.giveaway_participants.count_documents({"is_winner": True}),
        },
        "pending_payments": pending,
        "recent_users": recent_users,
        "recent_activity": recent_activity,
    }


# ---------------------------------------------------------------- users


def _paged(request: Request) -> tuple[int, int]:
    try:
        page = max(1, int(request.query_params.get("page", "1")))
    except ValueError:
        page = 1
    try:
        limit = min(200, max(1, int(request.query_params.get("limit", "25"))))
    except ValueError:
        limit = 25
    return page, limit


@router.get("/users")
def list_users(request: Request) -> dict[str, Any]:
    require_admin(request)
    page, limit = _paged(request)
    query: dict[str, Any] = {"role": "user"}
    status = request.query_params.get("status")
    if status in ("active", "suspended"):
        query["status"] = status
    verified = request.query_params.get("verified")
    if verified in ("true", "false"):
        query["is_verified"] = verified == "true"
    search = clean_str(request.query_params.get("search", ""), 100)
    if search:
        pattern = re.compile(re.escape(search), re.IGNORECASE)
        query["$or"] = [{"full_name": pattern}, {"email": pattern}, {"discord_username": pattern}]
    package_id = request.query_params.get("package_id")
    if package_id:
        pid = parse_oid(package_id, "package_id")
        interest_users = {d["user_id"] for d in db.package_interests.find({"package_id": pid}, {"user_id": 1})}
        participant_users = {d["user_id"] for d in db.cycle_participants.find({"package_id": pid}, {"user_id": 1})}
        query["_id"] = {"$in": list(interest_users | participant_users)}

    total = db.users.count_documents(query)
    users = list(db.users.find(query).sort("created_at", -1).skip((page - 1) * limit).limit(limit))
    ids = [u["_id"] for u in users]
    participation_map: dict[ObjectId, list[dict[str, Any]]] = {}
    for p in db.cycle_participants.find({"user_id": {"$in": ids}}):
        participation_map.setdefault(p["user_id"], []).append(p)
    progress_map: dict[ObjectId, int] = {}
    for r in db.round_progress.find({"user_id": {"$in": ids}}):
        progress_map[r["user_id"]] = progress_map.get(r["user_id"], 0) + int(r.get("eligible_rounds", 0))
    interest_map: dict[ObjectId, int] = {}
    for i in db.package_interests.find({"user_id": {"$in": ids}, "active": True}):
        interest_map[i["user_id"]] = interest_map.get(i["user_id"], 0) + 1
    giveaway_map: dict[ObjectId, int] = {}
    for g in db.giveaway_participants.find({"user_id": {"$in": ids}}):
        giveaway_map[g["user_id"]] = giveaway_map.get(g["user_id"], 0) + 1

    items = []
    for u in users:
        parts = participation_map.get(u["_id"], [])
        items.append(
            {
                "id": str(u["_id"]),
                "full_name": u.get("full_name", ""),
                "email": u.get("email", ""),
                "discord_username": u.get("discord_username", ""),
                "is_verified": bool(u.get("is_verified")),
                "status": u.get("status", "active"),
                "created_at": u.get("created_at"),
                "last_login_at": u.get("last_login_at"),
                "packages": sorted({p.get("package_name", "") for p in parts if p.get("package_name")}),
                "interests": interest_map.get(u["_id"], 0),
                "paid_entries": sum(1 for p in parts if p.get("status") in ("confirmed", "completed")),
                "wins": sum(1 for p in parts if p.get("result") == "won"),
                "eligible_rounds": progress_map.get(u["_id"], 0),
                "giveaway_entries": giveaway_map.get(u["_id"], 0),
            }
        )
    return {"items": items, "total": total, "page": page, "limit": limit, "pages": max(1, (total + limit - 1) // limit)}


@router.get("/users/{user_id}")
def user_detail(user_id: str, request: Request) -> dict[str, Any]:
    require_admin(request)
    uid = parse_oid(user_id, "user_id")
    user = db.users.find_one({"_id": uid})
    if not user or user.get("role") != "user":
        api_error(404, "USER_NOT_FOUND", "User not found.")
    packages = {p["_id"]: p.get("name", "") for p in db.packages.find({})}
    allocations = list(db.account_allocations.find({"user_id": uid}))
    progress_docs = list(db.round_progress.find({"user_id": uid}))
    loyalty = db.loyalty.find_one({"user_id": uid}) or {}
    rounds = [
        round_public(
            r,
            packages.get(r["package_id"], ""),
            next((a for a in allocations if a["package_id"] == r["package_id"]), None),
        )
        for r in progress_docs
    ]
    return {
        "user": {
            "id": str(user["_id"]),
            "full_name": user.get("full_name", ""),
            "email": user.get("email", ""),
            "discord_username": user.get("discord_username", ""),
            "is_verified": bool(user.get("is_verified")),
            "status": user.get("status", "active"),
            "created_at": user.get("created_at"),
            "verified_at": user.get("verified_at"),
            "last_login_at": user.get("last_login_at"),
        },
        "interests": [interest_public(i) for i in db.package_interests.find({"user_id": uid}).sort("created_at", -1)],
        "payments": [payment_public(p) for p in db.payments.find({"user_id": uid}).sort("created_at", -1)],
        "participations": [participant_public(p) for p in db.cycle_participants.find({"user_id": uid}).sort("created_at", -1)],
        "rounds": rounds,
        "allocations": [allocation_public(a) for a in allocations],
        "third_cycle": {
            "qualifying_cycles": int(loyalty.get("qualifying_cycles_count", 0)),
            "required_cycles": 3,
            "eligible": bool(loyalty.get("third_cycle_eligible")),
            "cycles": serialize(loyalty.get("qualifying_cycles", [])),
        },
        "giveaways": [
            {
                "id": str(g["_id"]),
                "giveaway_name": g.get("giveaway_name", ""),
                "status": g.get("status", "joined"),
                "is_winner": bool(g.get("is_winner")),
                "eligibility_verified": bool(g.get("eligibility_verified")),
                "prize_allocated": g.get("prize_allocated", ""),
                "joined_at": g.get("joined_at"),
            }
            for g in db.giveaway_participants.find({"user_id": uid}).sort("created_at", -1)
        ],
    }


class UserStatusIn(BaseModel):
    status: str


@router.patch("/users/{user_id}")
def update_user_status(user_id: str, payload: UserStatusIn, request: Request) -> dict[str, Any]:
    admin = require_admin(request)
    if payload.status not in ("active", "suspended"):
        api_error(422, "VALIDATION_ERROR", "Status must be active or suspended.", {"status": "Invalid status"})
    uid = parse_oid(user_id, "user_id")
    user = db.users.find_one({"_id": uid})
    if not user or user.get("role") != "user":
        api_error(404, "USER_NOT_FOUND", "User not found.")
    if user.get("status") == payload.status:
        return {"message": "No change.", "status": payload.status}
    now = utcnow()
    db.users.update_one({"_id": uid}, {"$set": {"status": payload.status, "updated_at": now}})
    if payload.status == "suspended":
        revoke_all_sessions(uid)
        send_email(
            user["email"],
            "Your FundX Network account has been suspended",
            "account_status",
            "Account suspended",
            "Your FundX Network account has been suspended. Contact support if you believe this is a mistake.",
            user_id=uid,
        )
    else:
        send_email(
            user["email"],
            "Your FundX Network account has been reactivated",
            "account_status",
            "Account reactivated",
            "Your FundX Network account is active again. You can sign in and manage your participation.",
            cta_label="Sign in",
            cta_url=frontend_link("login"),
            user_id=uid,
        )
    log_admin(admin, f"user_{payload.status}", "user", uid, f"{user.get('email')} -> {payload.status}")
    return {"message": f"User {payload.status}.", "status": payload.status}


# ------------------------------------------------------ owner / administrator accounts


class AdminAccountIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: str


class AdminStatusIn(BaseModel):
    status: str


def _admin_account_public(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(user["_id"]),
        "full_name": user.get("full_name", ""),
        "email": user.get("email", ""),
        "role": user.get("role", "admin"),
        "status": user.get("status", "active"),
        "created_at": user.get("created_at"),
        "last_login_at": user.get("last_login_at"),
    }


@router.get("/owner/admins")
def owner_list_admins(request: Request) -> dict[str, Any]:
    owner = require_owner(request)
    items = [
        _admin_account_public(u)
        for u in db.users.find({"role": {"$in": ["admin", "owner"]}}).sort("created_at", 1)
    ]
    return {"items": items, "owner_id": str(owner["_id"])}


@router.post("/owner/admins", status_code=201)
def owner_create_admin(payload: AdminAccountIn, request: Request) -> dict[str, Any]:
    owner = require_owner(request)
    full_name = " ".join(clean_str(payload.full_name, 80).split())
    email = normalize_email(payload.email)
    if len(full_name) < 2:
        api_error(422, "VALIDATION_ERROR", "Enter the administrator's full name.", {"full_name": "Enter at least 2 characters"})
    validate_password(payload.password)
    if db.users.find_one({"email": email, "realm": "admin"}):
        api_error(409, "EMAIL_IN_USE", "An administrator account with this email already exists.", {"email": "Email already registered"})
    now = utcnow()
    doc = {
        "full_name": full_name,
        "email": email,
        "password_hash": hash_password(payload.password),
        "discord_username": "",
        "role": "admin",
        "realm": "admin",
        "is_verified": True,
        "verified_at": now,
        "status": "active",
        "created_at": now,
        "updated_at": now,
        "last_login_at": None,
        "created_by": owner["_id"],
    }
    try:
        result = db.users.insert_one(doc)
    except Exception as exc:
        if "duplicate key" in str(exc).lower() or exc.__class__.__name__ == "DuplicateKeyError":
            api_error(409, "EMAIL_IN_USE", "An account with this email already exists.", {"email": "Email already registered"})
        raise
    doc["_id"] = result.inserted_id
    log_admin(owner, "admin_created", "admin", result.inserted_id, email)
    return {"message": f"Administrator account created for {email}.", "admin": _admin_account_public(doc)}


@router.patch("/owner/admins/{admin_id}")
def owner_update_admin(admin_id: str, payload: AdminStatusIn, request: Request) -> dict[str, Any]:
    owner = require_owner(request)
    if payload.status not in ("active", "suspended"):
        api_error(422, "VALIDATION_ERROR", "Status must be active or suspended.", {"status": "Invalid status"})
    uid = parse_oid(admin_id, "admin_id")
    target = db.users.find_one({"_id": uid})
    if not target or target.get("role") not in ("admin", "owner"):
        api_error(404, "ADMIN_NOT_FOUND", "Administrator not found.")
    if target.get("role") == "owner" or target["_id"] == owner["_id"]:
        api_error(403, "OWNER_PROTECTED", "The owner account cannot be changed from administrator management.")
    if target.get("status") == payload.status:
        return {"message": "No change.", "status": payload.status}
    now = utcnow()
    db.users.update_one({"_id": uid}, {"$set": {"status": payload.status, "updated_at": now}})
    if payload.status == "suspended":
        revoke_all_sessions(uid)
    log_admin(owner, f"admin_{payload.status}", "admin", uid, target.get("email", ""))
    return {"message": f"Administrator {payload.status}.", "status": payload.status}


@router.delete("/owner/admins/{admin_id}")
def owner_delete_admin(admin_id: str, request: Request) -> dict[str, Any]:
    owner = require_owner(request)
    uid = parse_oid(admin_id, "admin_id")
    target = db.users.find_one({"_id": uid})
    if not target or target.get("role") not in ("admin", "owner"):
        api_error(404, "ADMIN_NOT_FOUND", "Administrator not found.")
    if target.get("role") == "owner" or target["_id"] == owner["_id"]:
        api_error(403, "OWNER_PROTECTED", "The owner account cannot be removed.")
    revoke_all_sessions(uid)
    db.users.delete_one({"_id": uid})
    log_admin(owner, "admin_removed", "admin", uid, target.get("email", ""))
    return {"message": "Administrator account removed."}


# ---------------------------------------------------------------- interests


def _interest_items(query: dict[str, Any], page: int, limit: int) -> list[dict[str, Any]]:
    rows = list(
        db.package_interests.find(query)
        .sort("created_at", -1)
        .skip((page - 1) * limit)
        .limit(limit)
    )
    result = []
    for row in rows:
        payment = db.payments.find_one(
            {
                "user_id": row["user_id"],
                "package_id": row["package_id"],
                "cycle_id": row["cycle_id"],
                "status": {"$in": ["pending", "under_review", "approved"]},
            },
            sort=[("created_at", -1)],
        )
        participant = db.cycle_participants.find_one(
            {"user_id": row["user_id"], "package_id": row["package_id"], "cycle_id": row["cycle_id"]}
        )
        data = interest_public(row)
        data.update(
            {
                "user_name": row.get("user_name", ""),
                "user_email": row.get("user_email", ""),
                "payment_status": payment.get("status") if payment else "none",
                "payment_reference": payment.get("reference") if payment else "",
                "confirmed": bool(participant and participant.get("status") in ("confirmed", "completed")),
                "updated_at": row.get("updated_at"),
            }
        )
        result.append(data)
    return result


@router.get("/interests")
def list_interests(request: Request) -> dict[str, Any]:
    require_admin(request)
    page, limit = _paged(request)
    query: dict[str, Any] = {}
    package_id = request.query_params.get("package_id")
    if package_id:
        query["package_id"] = parse_oid(package_id, "package_id")
    cycle_id = request.query_params.get("cycle_id")
    if cycle_id:
        query["cycle_id"] = parse_oid(cycle_id, "cycle_id")
    status = request.query_params.get("status")
    if status in ("interested", "converted"):
        query["status"] = status
    active = request.query_params.get("active")
    if active in ("true", "false"):
        query["active"] = active == "true"

    total = db.package_interests.count_documents(query)
    packages = list(db.packages.find({}).sort("price_cents", 1))
    counts = [package_cycle_summary(p) for p in packages]
    return {
        "items": _interest_items(query, page, limit),
        "total": total,
        "page": page,
        "limit": limit,
        "pages": max(1, (total + limit - 1) // limit),
        "counts": counts,
    }


@router.get("/interests/export")
def export_interests(request: Request) -> StreamingResponse:
    require_admin(request)
    query: dict[str, Any] = {}
    package_id = request.query_params.get("package_id")
    if package_id:
        query["package_id"] = parse_oid(package_id, "package_id")
    cycle_id = request.query_params.get("cycle_id")
    if cycle_id:
        query["cycle_id"] = parse_oid(cycle_id, "cycle_id")

    def generate():
        buffer = io.StringIO()
        buffer.write("Name,Email,Package,Cycle,Status,Interest Date,Confirmed\n")
        for row in db.package_interests.find(query).sort("created_at", -1):
            confirmed = db.cycle_participants.find_one(
                {"user_id": row["user_id"], "package_id": row["package_id"], "cycle_id": row["cycle_id"]}
            )
            created = row.get("created_at")
            buffer.write(
                ",".join(
                    [
                        csv_safe(row.get("user_name", "")),
                        csv_safe(row.get("user_email", "")),
                        csv_safe(row.get("package_name", "")),
                        csv_safe(row.get("cycle_name", "")),
                        csv_safe(row.get("status", "")),
                        csv_safe(created.isoformat() if created else ""),
                        csv_safe("yes" if confirmed else "no"),
                    ]
                )
                + "\n"
            )
            if buffer.tell() > 20000:
                yield buffer.getvalue()
                buffer.seek(0)
                buffer.truncate(0)
        yield buffer.getvalue()

    return StreamingResponse(
        generate(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="fundx-interests.csv"'},
    )


# ---------------------------------------------------------------- payments


def _approve_payment(payment: dict[str, Any], admin: dict[str, Any], admin_note: str) -> dict[str, Any]:
    now = utcnow()
    if payment.get("status") == "approved":
        return payment
    if payment.get("status") == "rejected":
        api_error(409, "PAYMENT_FINALIZED", "This payment was already rejected.")
    package = db.packages.find_one({"_id": payment["package_id"]})
    cycle = db.cycles.find_one({"_id": payment["cycle_id"]})
    user = db.users.find_one({"_id": payment["user_id"]})
    if not package or not cycle:
        api_error(409, "INVALID_REFERENCE", "The package or cycle for this payment no longer exists.")
    if cycle.get("status") == "completed":
        api_error(409, "CYCLE_COMPLETED", "This cycle is already completed and cannot accept new entries.")
    if not user:
        api_error(404, "USER_NOT_FOUND", "The user for this payment no longer exists.")

    existing = db.cycle_participants.find_one(
        {"user_id": payment["user_id"], "package_id": payment["package_id"], "cycle_id": payment["cycle_id"]}
    )
    if existing and str(existing.get("payment_id")) != str(payment["_id"]):
        api_error(409, "PARTICIPATION_EXISTS", "This user already has a confirmed entry for this package and cycle.")

    if not existing:
        db.cycle_participants.insert_one(
            {
                "user_id": payment["user_id"],
                "user_name": user.get("full_name", ""),
                "user_email": user.get("email", ""),
                "package_id": payment["package_id"],
                "package_name": package.get("name", ""),
                "cycle_id": payment["cycle_id"],
                "cycle_name": cycle.get("name", ""),
                "payment_id": payment["_id"],
                "reference": payment.get("reference", ""),
                "status": "confirmed",
                "result": "pending",
                "is_winner": False,
                "confirmed_at": now,
                "completed_at": None,
                "created_at": now,
                "updated_at": now,
            }
        )
    ensure_round_progress(user, package)
    db.package_interests.update_many(
        {
            "user_id": payment["user_id"],
            "package_id": payment["package_id"],
            "cycle_id": payment["cycle_id"],
            "active": True,
        },
        {"$set": {"status": "converted", "updated_at": now}},
    )
    db.payments.update_one(
        {"_id": payment["_id"]},
        {
            "$set": {
                "status": "approved",
                "admin_note": admin_note,
                "reviewed_by": admin["_id"],
                "reviewed_by_name": admin.get("full_name", ""),
                "reviewed_at": now,
                "updated_at": now,
            }
        },
    )
    title = f"Payment approved — entry confirmed ({payment.get('reference', '')})"
    intro = (
        f"Your payment for the {package.get('name')} package ({cycle.get('name')}) has been verified and approved. "
        "Your giveaway entry is now confirmed."
    )
    details = [
        ("Reference", payment.get("reference", "")),
        ("Package", package.get("name", "")),
        ("Cycle", cycle.get("name", "")),
        ("Amount", f"${payment.get('amount', 0)}"),
        ("Status", "Approved — entry confirmed"),
    ]
    send_email(
        user["email"],
        title,
        "payment_approved",
        "Payment approved",
        intro,
        cta_label="View your dashboard",
        cta_url=frontend_link("client-dashboard"),
        details=details,
        user_id=user["_id"],
    )
    add_in_app(user["_id"], "payment_approved", title, intro, frontend_link("client-my-participation"))
    log_admin(admin, "approve_payment", "payment", payment["_id"], f"{payment.get('reference')} {user.get('email')}")
    return db.payments.find_one({"_id": payment["_id"]})


def _reject_payment(payment: dict[str, Any], admin: dict[str, Any], admin_note: str) -> dict[str, Any]:
    now = utcnow()
    if payment.get("status") == "rejected":
        return payment
    if payment.get("status") == "approved":
        api_error(409, "PAYMENT_FINALIZED", "This payment was already approved.")
    user = db.users.find_one({"_id": payment["user_id"]})
    db.payments.update_one(
        {"_id": payment["_id"]},
        {
            "$set": {
                "status": "rejected",
                "active": False,
                "admin_note": admin_note,
                "reviewed_by": admin["_id"],
                "reviewed_by_name": admin.get("full_name", ""),
                "reviewed_at": now,
                "updated_at": now,
            }
        },
    )
    if user:
        reason = admin_note or "The payment details could not be verified."
        title = f"Payment could not be verified ({payment.get('reference', '')})"
        intro = (
            f"Unfortunately, your payment for the {payment.get('package_name')} package could not be verified. "
            f"Reason: {reason}. You may submit a new payment with the correct details."
        )
        send_email(
            user["email"],
            title,
            "payment_rejected",
            "Payment could not be verified",
            intro,
            cta_label="View payment history",
            cta_url=frontend_link("client-payment-history"),
            details=[
                ("Reference", payment.get("reference", "")),
                ("Package", payment.get("package_name", "")),
                ("Reason", reason),
            ],
            user_id=user["_id"],
        )
        add_in_app(user["_id"], "payment_rejected", title, intro, frontend_link("client-payment-history"))
    log_admin(admin, "reject_payment", "payment", payment["_id"], f"{payment.get('reference')} {payment.get('user_email')}")
    return db.payments.find_one({"_id": payment["_id"]})


@router.get("/payments")
def list_payments(request: Request) -> dict[str, Any]:
    require_admin(request)
    page, limit = _paged(request)
    query: dict[str, Any] = {}
    status = request.query_params.get("status")
    if status in ("pending", "under_review", "approved", "rejected"):
        query["status"] = status
    package_id = request.query_params.get("package_id")
    if package_id:
        query["package_id"] = parse_oid(package_id, "package_id")
    search = clean_str(request.query_params.get("search", ""), 100)
    if search:
        pattern = re.compile(re.escape(search), re.IGNORECASE)
        query["$or"] = [{"reference": pattern}, {"user_name": pattern}, {"user_email": pattern}, {"transaction_id": pattern}]
    total = db.payments.count_documents(query)
    items = list(db.payments.find(query).sort("created_at", -1).skip((page - 1) * limit).limit(limit))
    return {
        "items": [payment_public(p) for p in items],
        "total": total,
        "page": page,
        "limit": limit,
        "pages": max(1, (total + limit - 1) // limit),
        "counts": {
            "pending": db.payments.count_documents({"status": "pending"}),
            "under_review": db.payments.count_documents({"status": "under_review"}),
            "approved": db.payments.count_documents({"status": "approved"}),
            "rejected": db.payments.count_documents({"status": "rejected"}),
        },
    }


@router.get("/payments/{payment_id}")
def admin_payment_detail(payment_id: str, request: Request) -> dict[str, Any]:
    require_admin(request)
    payment = db.payments.find_one({"_id": parse_oid(payment_id, "payment_id")})
    if not payment:
        api_error(404, "PAYMENT_NOT_FOUND", "Payment not found.")
    user = db.users.find_one({"_id": payment["user_id"]})
    data = payment_public(payment, include_user=True)
    data["user_detail"] = {
        "id": str(user["_id"]) if user else None,
        "is_verified": bool(user.get("is_verified")) if user else False,
        "status": user.get("status", "") if user else "",
        "discord_username": user.get("discord_username", "") if user else "",
        "created_at": user.get("created_at") if user else None,
    } if user else None
    return {"payment": data}


class PaymentReviewIn(BaseModel):
    status: str
    admin_note: str | None = Field(default=None, max_length=500)


@router.patch("/payments/{payment_id}")
def review_payment(payment_id: str, payload: PaymentReviewIn, request: Request) -> dict[str, Any]:
    admin = require_admin(request)
    if payload.status not in ("under_review", "approved", "rejected"):
        api_error(422, "VALIDATION_ERROR", "Invalid payment status.", {"status": "Invalid status"})
    payment = db.payments.find_one({"_id": parse_oid(payment_id, "payment_id")})
    if not payment:
        api_error(404, "PAYMENT_NOT_FOUND", "Payment not found.")
    note = clean_str(payload.admin_note or "", 500)

    if payload.status == "under_review":
        if payment.get("status") in ("approved", "rejected"):
            api_error(409, "PAYMENT_FINALIZED", "This payment has already been finalized.")
        now = utcnow()
        db.payments.update_one(
            {"_id": payment["_id"]},
            {"$set": {"status": "under_review", "admin_note": note or payment.get("admin_note", ""), "updated_at": now}},
        )
        add_in_app(
            payment["user_id"],
            "payment_under_review",
            "Payment under review",
            f"Your payment {payment.get('reference')} is being reviewed by our team.",
            frontend_link("client-payment-history"),
        )
        log_admin(admin, "review_payment", "payment", payment["_id"], f"{payment.get('reference')} -> under_review")
        updated = db.payments.find_one({"_id": payment["_id"]})
    elif payload.status == "approved":
        updated = _approve_payment(payment, admin, note)
    else:
        updated = _reject_payment(payment, admin, note)
    return {"message": "Payment updated.", "payment": payment_public(updated)}


# ---------------------------------------------------------------- cycles


class CycleIn(BaseModel):
    package_id: str
    name: str | None = Field(default=None, max_length=80)
    starts_at: str | None = None
    ends_at: str | None = None


class CycleUpdateIn(BaseModel):
    name: str | None = Field(default=None, max_length=80)
    starts_at: str | None = None
    ends_at: str | None = None


class PaymentCollectionIn(BaseModel):
    open: bool


class WinnersIn(BaseModel):
    participant_ids: list[str] = Field(default_factory=list)


class CompleteCycleIn(BaseModel):
    notes: str | None = Field(default=None, max_length=500)


def _cycle_payload(cycle: dict[str, Any]) -> dict[str, Any]:
    data = cycle_public(cycle)
    data["interest_count"] = db.package_interests.count_documents({"cycle_id": cycle["_id"], "active": True})
    data["confirmed_count"] = db.cycle_participants.count_documents(
        {"cycle_id": cycle["_id"], "status": {"$in": ["confirmed", "completed"]}}
    )
    data["winners_count"] = db.cycle_participants.count_documents({"cycle_id": cycle["_id"], "is_winner": True})
    return data


@router.get("/cycles")
def list_cycles(request: Request) -> dict[str, Any]:
    require_admin(request)
    query: dict[str, Any] = {}
    package_id = request.query_params.get("package_id")
    if package_id:
        query["package_id"] = parse_oid(package_id, "package_id")
    status = request.query_params.get("status")
    if status in ("upcoming", "active", "completed"):
        query["status"] = status
    cycles = list(db.cycles.find(query).sort([("created_at", -1)]))
    packages = [package_public(p) for p in db.packages.find({}).sort("price_cents", 1)]
    return {"items": [_cycle_payload(c) for c in cycles], "packages": packages}


@router.post("/cycles", status_code=201)
def create_cycle(payload: CycleIn, request: Request) -> dict[str, Any]:
    admin = require_admin(request)
    pid = parse_oid(payload.package_id, "package_id")
    package = db.packages.find_one({"_id": pid})
    if not package:
        api_error(404, "PACKAGE_NOT_FOUND", "Package not found.")
    now = utcnow()
    starts_at = parse_dt(payload.starts_at) or now
    ends_at = parse_dt(payload.ends_at) or (now + timedelta(days=5))
    if ends_at <= starts_at:
        api_error(422, "INVALID_DATES", "The end date must be after the start date.", {"ends_at": "Must be after the start date"})
    cycle_number = db.cycles.count_documents({"package_id": pid}) + 1
    name = clean_str(payload.name, 80) or f"Cycle {cycle_number}"
    is_active_window = starts_at <= now < ends_at
    if is_active_window and db.cycles.find_one({"package_id": pid, "status": "active"}):
        api_error(409, "ACTIVE_CYCLE_EXISTS", "An active cycle already exists for this package. Complete it first.")

    doc = {
        "package_id": pid,
        "package_name": package.get("name", ""),
        "name": name,
        "cycle_number": cycle_number,
        "starts_at": starts_at,
        "ends_at": ends_at,
        "status": "active" if is_active_window else "upcoming",
        "payment_collection_open": False,
        "min_participants": package.get("min_participants", 25),
        "winners_per_cycle": package.get("winners_per_cycle", 3),
        "created_by": admin["_id"],
        "created_at": now,
        "updated_at": now,
        "activated_at": now if is_active_window else None,
        "completed_at": None,
    }
    result = db.cycles.insert_one(doc)
    doc["_id"] = result.inserted_id
    if is_active_window:
        notify_cycle_activation(doc)
    log_admin(admin, "create_cycle", "cycle", doc["_id"], f"{name} ({package.get('name')})")
    return {"message": "Cycle created.", "cycle": _cycle_payload(doc)}


@router.patch("/cycles/{cycle_id}")
def update_cycle(cycle_id: str, payload: CycleUpdateIn, request: Request) -> dict[str, Any]:
    admin = require_admin(request)
    cycle = db.cycles.find_one({"_id": parse_oid(cycle_id, "cycle_id")})
    if not cycle:
        api_error(404, "CYCLE_NOT_FOUND", "Cycle not found.")
    if cycle.get("status") == "completed":
        api_error(409, "CYCLE_COMPLETED", "Completed cycles are archived and cannot be edited.")
    update: dict[str, Any] = {"updated_at": utcnow()}
    if payload.name is not None and clean_str(payload.name, 80):
        update["name"] = clean_str(payload.name, 80)
    if payload.starts_at is not None:
        update["starts_at"] = parse_dt(payload.starts_at)
    if payload.ends_at is not None:
        update["ends_at"] = parse_dt(payload.ends_at)
    starts_at = update.get("starts_at", cycle.get("starts_at"))
    ends_at = update.get("ends_at", cycle.get("ends_at"))
    if starts_at and ends_at and ends_at <= starts_at:
        api_error(422, "INVALID_DATES", "The end date must be after the start date.", {"ends_at": "Must be after the start date"})
    db.cycles.update_one({"_id": cycle["_id"]}, {"$set": update})
    log_admin(admin, "update_cycle", "cycle", cycle["_id"], ", ".join(k for k in update if k != "updated_at"))
    return {"message": "Cycle updated.", "cycle": _cycle_payload(db.cycles.find_one({"_id": cycle["_id"]}))}


@router.post("/cycles/{cycle_id}/activate")
def activate_cycle(cycle_id: str, request: Request) -> dict[str, Any]:
    admin = require_admin(request)
    cycle = db.cycles.find_one({"_id": parse_oid(cycle_id, "cycle_id")})
    if not cycle:
        api_error(404, "CYCLE_NOT_FOUND", "Cycle not found.")
    if cycle.get("status") == "active":
        return {"message": "Cycle is already active.", "cycle": _cycle_payload(cycle)}
    if cycle.get("status") == "completed":
        api_error(409, "CYCLE_COMPLETED", "Completed cycles cannot be reactivated. Create the next cycle instead.")
    if db.cycles.find_one({"package_id": cycle["package_id"], "status": "active"}):
        api_error(409, "ACTIVE_CYCLE_EXISTS", "Another active cycle exists for this package. Complete it first.")
    now = utcnow()
    starts_at = cycle.get("starts_at") or now
    ends_at = cycle.get("ends_at") or (now + timedelta(days=5))
    if ends_at <= now:
        ends_at = now + timedelta(days=5)
    db.cycles.update_one(
        {"_id": cycle["_id"]},
        {"$set": {"status": "active", "starts_at": min(starts_at, now), "ends_at": ends_at, "activated_at": now, "updated_at": now}},
    )
    fresh = db.cycles.find_one({"_id": cycle["_id"]})
    notified = notify_cycle_activation(fresh)
    log_admin(admin, "activate_cycle", "cycle", cycle["_id"], f"{fresh.get('name')} ({fresh.get('package_name')})")
    return {"message": f"Cycle activated. {notified} member(s) notified.", "cycle": _cycle_payload(fresh), "notified": notified}


@router.post("/cycles/{cycle_id}/payment-collection")
def toggle_payment_collection(cycle_id: str, payload: PaymentCollectionIn, request: Request) -> dict[str, Any]:
    admin = require_admin(request)
    cycle = db.cycles.find_one({"_id": parse_oid(cycle_id, "cycle_id")})
    if not cycle:
        api_error(404, "CYCLE_NOT_FOUND", "Cycle not found.")
    if cycle.get("status") == "completed":
        api_error(409, "CYCLE_COMPLETED", "Completed cycles cannot be modified.")
    if payload.open and cycle.get("status") != "active":
        api_error(409, "CYCLE_NOT_ACTIVE", "Activate the cycle before opening payment collection.")
    now = utcnow()
    db.cycles.update_one(
        {"_id": cycle["_id"]},
        {"$set": {"payment_collection_open": payload.open, "updated_at": now}},
    )
    if payload.open:
        for interest in db.package_interests.find({"cycle_id": cycle["_id"], "active": True}):
            add_in_app(
                interest["user_id"],
                "payment_open",
                f"Payment collection is open — {cycle.get('package_name')}",
                f"Payment collection is now open for {cycle.get('package_name')} ({cycle.get('name')}). Submit your payment proof to confirm your entry.",
                frontend_link("client-payment-history"),
            )
    log_admin(
        admin,
        "payment_collection_open" if payload.open else "payment_collection_closed",
        "cycle",
        cycle["_id"],
        f"{cycle.get('package_name')} {cycle.get('name')}",
    )
    return {"message": "Payment collection opened." if payload.open else "Payment collection closed.", "cycle": _cycle_payload(db.cycles.find_one({"_id": cycle["_id"]}))}


@router.get("/cycles/{cycle_id}")
def cycle_detail(cycle_id: str, request: Request) -> dict[str, Any]:
    require_admin(request)
    cycle = db.cycles.find_one({"_id": parse_oid(cycle_id, "cycle_id")})
    if not cycle:
        api_error(404, "CYCLE_NOT_FOUND", "Cycle not found.")
    participants = [
        participant_public(p)
        for p in db.cycle_participants.find({"cycle_id": cycle["_id"]}).sort("confirmed_at", 1)
    ]
    interests = _interest_items({"cycle_id": cycle["_id"], "active": True}, 1, 200)
    payload = _cycle_payload(cycle)
    payload["participants"] = participants
    payload["interests"] = interests
    payload["package"] = package_public(db.packages.find_one({"_id": cycle["package_id"]}) or {})
    return {"cycle": payload}


@router.post("/cycles/{cycle_id}/winners")
def set_cycle_winners(cycle_id: str, payload: WinnersIn, request: Request) -> dict[str, Any]:
    admin = require_admin(request)
    cycle = db.cycles.find_one({"_id": parse_oid(cycle_id, "cycle_id")})
    if not cycle:
        api_error(404, "CYCLE_NOT_FOUND", "Cycle not found.")
    if cycle.get("status") == "completed":
        api_error(409, "CYCLE_COMPLETED", "Winners for a completed cycle cannot be changed.")
    ids = [parse_oid(pid, "participant_ids") for pid in payload.participant_ids]
    limit = int(cycle.get("winners_per_cycle", 3))
    if len(ids) > limit:
        api_error(422, "TOO_MANY_WINNERS", f"Select up to {limit} winners per package per cycle.", {"participant_ids": f"Maximum {limit} winners"})
    participants = list(db.cycle_participants.find({"cycle_id": cycle["_id"], "_id": {"$in": ids}}))
    if len(participants) != len(set(ids)):
        api_error(422, "INVALID_WINNER", "Every selected winner must be a confirmed participant in this cycle.")
    if any(p.get("status") not in ("confirmed",) for p in participants):
        api_error(422, "INVALID_WINNER", "Only confirmed participants can be selected as winners.")

    db.cycle_participants.update_many({"cycle_id": cycle["_id"], "status": "confirmed"}, {"$set": {"is_winner": False, "updated_at": utcnow()}})
    if ids:
        db.cycle_participants.update_many(
            {"_id": {"$in": ids}}, {"$set": {"is_winner": True, "updated_at": utcnow()}}
        )
    log_admin(admin, "set_cycle_winners", "cycle", cycle["_id"], f"{len(ids)} winner(s) selected")
    return {"message": "Winners updated.", "cycle": _cycle_payload(db.cycles.find_one({"_id": cycle["_id"]}))}


@router.post("/cycles/{cycle_id}/complete")
def complete_cycle_endpoint(cycle_id: str, payload: CompleteCycleIn, request: Request) -> dict[str, Any]:
    admin = require_admin(request)
    cycle = db.cycles.find_one({"_id": parse_oid(cycle_id, "cycle_id")})
    if not cycle:
        api_error(404, "CYCLE_NOT_FOUND", "Cycle not found.")
    summary = complete_cycle(cycle, admin, clean_str(payload.notes or "", 500))
    fresh = db.cycles.find_one({"_id": cycle["_id"]})
    return {"message": "Cycle completed.", "summary": serialize(summary), "cycle": _cycle_payload(fresh)}


@router.post("/cycles/{cycle_id}/next", status_code=201)
def start_next_cycle(cycle_id: str, request: Request) -> dict[str, Any]:
    admin = require_admin(request)
    source = db.cycles.find_one({"_id": parse_oid(cycle_id, "cycle_id")})
    if not source:
        api_error(404, "CYCLE_NOT_FOUND", "Cycle not found.")
    if source.get("status") == "active":
        api_error(409, "CYCLE_ACTIVE", "Complete the current cycle before starting the next one.")
    package = db.packages.find_one({"_id": source["package_id"]})
    if not package:
        api_error(404, "PACKAGE_NOT_FOUND", "Package not found.")
    if db.cycles.find_one({"package_id": package["_id"], "status": "active"}):
        api_error(409, "ACTIVE_CYCLE_EXISTS", "An active cycle already exists for this package. Complete it first.")

    now = utcnow()
    duration = (source.get("ends_at") - source.get("starts_at")) if source.get("starts_at") and source.get("ends_at") else timedelta(days=5)
    duration = duration if duration > timedelta(hours=1) else timedelta(days=5)
    cycle_number = db.cycles.count_documents({"package_id": package["_id"]}) + 1
    doc = {
        "package_id": package["_id"],
        "package_name": package.get("name", ""),
        "name": f"Cycle {cycle_number}",
        "cycle_number": cycle_number,
        "starts_at": now,
        "ends_at": now + duration,
        "status": "active",
        "payment_collection_open": False,
        "min_participants": package.get("min_participants", 25),
        "winners_per_cycle": package.get("winners_per_cycle", 3),
        "created_by": admin["_id"],
        "created_at": now,
        "updated_at": now,
        "activated_at": now,
        "completed_at": None,
    }
    result = db.cycles.insert_one(doc)
    doc["_id"] = result.inserted_id
    notified = notify_cycle_activation(doc)
    log_admin(admin, "start_next_cycle", "cycle", doc["_id"], f"{doc['name']} ({package.get('name')})")
    return {"message": f"Next cycle started. {notified} member(s) notified.", "cycle": _cycle_payload(doc), "notified": notified}


# ---------------------------------------------------------------- participants


@router.get("/participants")
def list_participants(request: Request) -> dict[str, Any]:
    require_admin(request)
    page, limit = _paged(request)
    query: dict[str, Any] = {}
    cycle_id = request.query_params.get("cycle_id")
    if cycle_id:
        query["cycle_id"] = parse_oid(cycle_id, "cycle_id")
    package_id = request.query_params.get("package_id")
    if package_id:
        query["package_id"] = parse_oid(package_id, "package_id")
    status = request.query_params.get("status")
    if status in ("confirmed", "completed"):
        query["status"] = status
    total = db.cycle_participants.count_documents(query)
    rows = list(db.cycle_participants.find(query).sort("created_at", -1).skip((page - 1) * limit).limit(limit))
    return {
        "items": [participant_public(p) for p in rows],
        "total": total,
        "page": page,
        "limit": limit,
        "pages": max(1, (total + limit - 1) // limit),
    }


# ---------------------------------------------------------------- packages


class PackageUpdateIn(BaseModel):
    name: str | None = Field(default=None, max_length=60)
    price: int | None = None
    opportunity_value: int | None = None
    opportunity_label: str | None = Field(default=None, max_length=30)
    min_participants: int | None = None
    winners_per_cycle: int | None = None
    description: str | None = Field(default=None, max_length=400)
    status: str | None = None


@router.get("/packages")
def admin_packages(request: Request) -> dict[str, Any]:
    require_admin(request)
    packages = list(db.packages.find({}).sort("price_cents", 1))
    return {"items": [package_cycle_summary(p) for p in packages]}


@router.patch("/packages/{package_id}")
def update_package(package_id: str, payload: PackageUpdateIn, request: Request) -> dict[str, Any]:
    admin = require_admin(request)
    package = db.packages.find_one({"_id": parse_oid(package_id, "package_id")})
    if not package:
        api_error(404, "PACKAGE_NOT_FOUND", "Package not found.")
    update: dict[str, Any] = {"updated_at": utcnow()}
    if payload.name is not None:
        name = clean_str(payload.name, 60)
        if len(name) < 2:
            api_error(422, "VALIDATION_ERROR", "Enter a package name.", {"name": "Too short"})
        update["name"] = name
    if payload.price is not None:
        if payload.price < 1 or payload.price > 100000:
            api_error(422, "VALIDATION_ERROR", "Price must be between 1 and 100000.", {"price": "Out of range"})
        update["price"] = payload.price
        update["price_cents"] = payload.price * 100
    if payload.opportunity_value is not None:
        if payload.opportunity_value < 0:
            api_error(422, "VALIDATION_ERROR", "Opportunity value cannot be negative.", {"opportunity_value": "Invalid"})
        update["opportunity_value"] = payload.opportunity_value
        if payload.opportunity_label:
            update["opportunity_label"] = clean_str(payload.opportunity_label, 30)
        else:
            update["opportunity_label"] = f"{payload.opportunity_value:,}"
    if payload.opportunity_label is not None and payload.opportunity_value is None:
        update["opportunity_label"] = clean_str(payload.opportunity_label, 30)
    if payload.min_participants is not None:
        if payload.min_participants < 1 or payload.min_participants > 100000:
            api_error(422, "VALIDATION_ERROR", "Minimum participants must be at least 1.", {"min_participants": "Invalid"})
        update["min_participants"] = payload.min_participants
    if payload.winners_per_cycle is not None:
        if payload.winners_per_cycle < 1 or payload.winners_per_cycle > 10:
            api_error(422, "VALIDATION_ERROR", "Winners per cycle must be between 1 and 10.", {"winners_per_cycle": "Invalid"})
        update["winners_per_cycle"] = payload.winners_per_cycle
    if payload.description is not None:
        update["description"] = clean_str(payload.description, 400)
    if payload.status is not None:
        if payload.status not in ("active", "inactive"):
            api_error(422, "VALIDATION_ERROR", "Invalid package status.", {"status": "Invalid"})
        update["status"] = payload.status
    db.packages.update_one({"_id": package["_id"]}, {"$set": update})
    cycle_sync = {}
    if "min_participants" in update:
        cycle_sync["min_participants"] = update["min_participants"]
    if "winners_per_cycle" in update:
        cycle_sync["winners_per_cycle"] = update["winners_per_cycle"]
    if cycle_sync:
        db.cycles.update_many(
            {"package_id": package["_id"], "status": {"$in": ["active", "upcoming"]}},
            {"$set": {**cycle_sync, "updated_at": utcnow()}},
        )
    log_admin(admin, "update_package", "package", package["_id"], ", ".join(k for k in update if k != "updated_at"))
    return {"message": "Package updated.", "package": package_cycle_summary(db.packages.find_one({"_id": package["_id"]}))}


# ---------------------------------------------------------------- loyalty & allocations


@router.get("/loyalty")
def admin_loyalty(request: Request) -> dict[str, Any]:
    require_admin(request)
    packages = {p["_id"]: p.get("name", "") for p in db.packages.find({})}
    progress_docs = list(db.round_progress.find({}).sort([("eligible_rounds", -1), ("updated_at", -1)]))
    allocations = list(db.account_allocations.find({}).sort("updated_at", -1))
    level = request.query_params.get("level", "all")
    rounds = []
    for progress in progress_docs:
        allocation = next((a for a in allocations if a["user_id"] == progress["user_id"] and a["package_id"] == progress["package_id"]), None)
        eligible_rounds = int(progress.get("eligible_rounds", 0))
        status = progress.get("status", "in_progress")
        if level == "approaching" and not (status == "in_progress" and eligible_rounds >= 3):
            continue
        if level == "eligible" and status == "in_progress":
            continue
        rounds.append(round_public(progress, packages.get(progress["package_id"], ""), allocation))

    loyalty_docs = list(db.loyalty.find({}).sort("qualifying_cycles_count", -1))
    third_cycle = [
        {
            "id": str(l["_id"]),
            "user_id": str(l["user_id"]),
            "user_name": l.get("user_name", ""),
            "user_email": l.get("user_email", ""),
            "qualifying_cycles": int(l.get("qualifying_cycles_count", 0)),
            "required_cycles": 3,
            "eligible": bool(l.get("third_cycle_eligible")),
            "eligible_at": l.get("third_cycle_eligible_at"),
            "cycles": serialize(l.get("qualifying_cycles", [])),
        }
        for l in loyalty_docs
    ]

    in_progress = [p for p in progress_docs if p.get("status") == "in_progress"]
    return {
        "rounds": rounds,
        "allocations": [allocation_public(a) for a in allocations],
        "third_cycle": third_cycle,
        "stats": {
            "tracking": len(progress_docs),
            "approaching": len([p for p in in_progress if int(p.get("eligible_rounds", 0)) >= 3]),
            "eligible_pending": len([a for a in allocations if a.get("status") in ("eligible", "under_admin_review", "approved")]),
            "account_assigned": len([a for a in allocations if a.get("status") == "account_assigned"]),
            "completed": len([a for a in allocations if a.get("status") == "completed"]),
            "third_cycle_eligible": len([l for l in loyalty_docs if l.get("third_cycle_eligible")]),
        },
    }


class AllocationIn(BaseModel):
    action: str | None = None
    account_provider: str | None = Field(default=None, max_length=120)
    account_type: str | None = Field(default=None, max_length=80)
    account_size: str | None = Field(default=None, max_length=40)
    delivery_status: str | None = Field(default=None, max_length=120)
    admin_note: str | None = Field(default=None, max_length=500)


@router.patch("/allocations/{allocation_id}")
def update_allocation(allocation_id: str, payload: AllocationIn, request: Request) -> dict[str, Any]:
    admin = require_admin(request)
    allocation = db.account_allocations.find_one({"_id": parse_oid(allocation_id, "allocation_id")})
    if not allocation:
        api_error(404, "ALLOCATION_NOT_FOUND", "Eligibility record not found.")
    user = db.users.find_one({"_id": allocation["user_id"]})
    if not user:
        api_error(404, "USER_NOT_FOUND", "The user for this record no longer exists.")
    now = utcnow()
    action = payload.action or "update"
    if action not in ("verify", "approve", "assign", "complete", "update"):
        api_error(422, "VALIDATION_ERROR", "Invalid action.", {"action": "Invalid action"})

    update: dict[str, Any] = {"updated_at": now, "verified_by": admin["_id"], "verified_by_name": admin.get("full_name", "")}
    if payload.admin_note is not None:
        update["admin_note"] = clean_str(payload.admin_note, 500)
    if payload.account_provider is not None:
        update["account_provider"] = clean_str(payload.account_provider, 120)
    if payload.account_type is not None:
        update["account_type"] = clean_str(payload.account_type, 80)
    if payload.account_size is not None:
        update["account_size"] = clean_str(payload.account_size, 40)
    if payload.delivery_status is not None:
        update["delivery_status"] = clean_str(payload.delivery_status, 120)

    current = allocation.get("status", "eligible")
    new_status = current
    title = ""
    intro = ""
    category = "account_allocation"

    if action == "verify":
        if current != "eligible":
            api_error(409, "INVALID_TRANSITION", "Only eligible records can be moved to admin review.")
        new_status = "under_admin_review"
        title = "Five-round eligibility under review"
        intro = "Our team is verifying your five-round eligibility. You'll be notified once it is approved."
        category = "five_round_eligibility"
    elif action == "approve":
        if current not in ("eligible", "under_admin_review"):
            api_error(409, "INVALID_TRANSITION", "This record cannot be approved from its current status.")
        new_status = "approved"
        update["approved_at"] = now
        title = "Five-round eligibility approved"
        intro = f"Your five-round benefit eligibility for the {allocation.get('package_name')} package has been approved. Our team will assign your funded account shortly."
    elif action == "assign":
        if current not in ("approved", "under_admin_review"):
            api_error(409, "INVALID_TRANSITION", "Approve the record before assigning an account.")
        provider = update.get("account_provider", allocation.get("account_provider", ""))
        size = update.get("account_size", allocation.get("account_size", ""))
        if not provider or not size:
            api_error(422, "VALIDATION_ERROR", "Select a partner firm and account size.", {"account_provider": "Required for assignment"})
        new_status = "account_assigned"
        update["assigned_at"] = now
        update.setdefault("delivery_status", allocation.get("delivery_status") or "Pending delivery")
        title = "Your funded account allocation is ready"
        intro = f"Your funded account has been assigned through {provider}, funded by FundX Network, for the {allocation.get('package_name')} package."
    elif action == "complete":
        if current != "account_assigned":
            api_error(409, "INVALID_TRANSITION", "Assign the account before marking it completed.")
        new_status = "completed"
        update["completed_at"] = now
        update["delivery_status"] = clean_str(payload.delivery_status, 120) or "Delivered"
        title = "Your funded account allocation is complete"
        intro = f"Your funded account allocation for the {allocation.get('package_name')} package has been marked complete. Congratulations!"
    else:
        if payload.delivery_status is not None:
            title = "Account delivery update"
            intro = f"Update on your funded account allocation: {update.get('delivery_status', '')}."

    update["status"] = new_status
    db.account_allocations.update_one({"_id": allocation["_id"]}, {"$set": update})
    db.round_progress.update_one(
        {"user_id": allocation["user_id"], "package_id": allocation["package_id"]},
        {"$set": {"status": new_status, "updated_at": now}},
    )
    if title and action != "update":
        provider = update.get("account_provider", allocation.get("account_provider", ""))
        details = [
            ("Package", allocation.get("package_name", "")),
            ("Status", new_status.replace("_", " ").title()),
        ]
        if provider:
            details.append(("Partner firm", provider))
        if update.get("account_type", allocation.get("account_type")):
            details.append(("Account type", update.get("account_type", allocation.get("account_type"))))
        if update.get("account_size", allocation.get("account_size")):
            details.append(("Account size", update.get("account_size", allocation.get("account_size"))))
        if update.get("delivery_status", allocation.get("delivery_status")):
            details.append(("Delivery", update.get("delivery_status", allocation.get("delivery_status"))))
        send_email(
            user["email"],
            title,
            category,
            title,
            intro,
            cta_label="View your progress",
            cta_url=frontend_link("client-five-round-progress"),
            details=details,
            user_id=user["_id"],
        )
        add_in_app(user["_id"], category, title, intro, frontend_link("client-five-round-progress"))
    log_admin(admin, f"allocation_{action}", "allocation", allocation["_id"], f"{allocation.get('user_email')} -> {new_status}")
    return {"message": "Eligibility record updated.", "allocation": allocation_public(db.account_allocations.find_one({"_id": allocation["_id"]}))}


# ---------------------------------------------------------------- giveaways


class GiveawayIn(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    description: str = Field(default="", max_length=1000)
    prize_details: str = Field(default="", max_length=500)
    type: str = "general"
    starts_at: str | None = None
    ends_at: str | None = None
    winners_count: int = 3
    status: str | None = None


class GiveawayUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    prize_details: str | None = Field(default=None, max_length=500)
    type: str | None = None
    starts_at: str | None = None
    ends_at: str | None = None
    winners_count: int | None = None
    status: str | None = None


class GiveawayParticipantIn(BaseModel):
    eligibility_verified: bool | None = None
    status: str | None = None
    prize_allocated: str | None = Field(default=None, max_length=200)
    admin_approved: bool | None = None


class GiveawayWinnersIn(BaseModel):
    participant_ids: list[str] = Field(default_factory=list)
    prize_allocated: str | None = Field(default=None, max_length=200)


def _giveaway_admin_payload(g: dict[str, Any]) -> dict[str, Any]:
    data = giveaway_public(g)
    data["participants_count"] = db.giveaway_participants.count_documents({"giveaway_id": g["_id"]})
    data["winners_count_selected"] = db.giveaway_participants.count_documents({"giveaway_id": g["_id"], "is_winner": True})
    return data


@router.get("/giveaways")
def admin_giveaways(request: Request) -> dict[str, Any]:
    require_admin(request)
    docs = list(db.giveaways.find({}).sort("created_at", -1))
    eligible_count = db.loyalty.count_documents({"third_cycle_eligible": True})
    return {
        "items": [_giveaway_admin_payload(g) for g in docs],
        "third_cycle_eligible_users": eligible_count,
    }


@router.post("/giveaways", status_code=201)
def create_giveaway(payload: GiveawayIn, request: Request) -> dict[str, Any]:
    admin = require_admin(request)
    if payload.type not in ("general", "third_cycle_loyalty"):
        api_error(422, "VALIDATION_ERROR", "Invalid giveaway type.", {"type": "Invalid type"})
    if payload.winners_count < 1 or payload.winners_count > 50:
        api_error(422, "VALIDATION_ERROR", "Winners count must be between 1 and 50.", {"winners_count": "Invalid"})
    now = utcnow()
    starts_at = parse_dt(payload.starts_at) or now
    ends_at = parse_dt(payload.ends_at) or (now + timedelta(days=14))
    if ends_at <= starts_at:
        api_error(422, "INVALID_DATES", "The end date must be after the start date.", {"ends_at": "Must be after the start date"})
    status = payload.status if payload.status in ("draft", "upcoming", "active") else None
    if status is None:
        if now < starts_at:
            status = "upcoming"
        elif now >= ends_at:
            status = "closed"
        else:
            status = "active"
    doc = {
        "name": clean_str(payload.name, 120),
        "description": clean_str(payload.description, 1000),
        "prize_details": clean_str(payload.prize_details, 500),
        "type": payload.type,
        "starts_at": starts_at,
        "ends_at": ends_at,
        "status": status,
        "winners_count": payload.winners_count,
        "created_by": admin["_id"],
        "published_at": None,
        "created_at": now,
        "updated_at": now,
    }
    result = db.giveaways.insert_one(doc)
    doc["_id"] = result.inserted_id
    log_admin(admin, "create_giveaway", "giveaway", doc["_id"], doc["name"])
    return {"message": "Giveaway created.", "giveaway": _giveaway_admin_payload(doc)}


@router.patch("/giveaways/{giveaway_id}")
def update_giveaway(giveaway_id: str, payload: GiveawayUpdateIn, request: Request) -> dict[str, Any]:
    admin = require_admin(request)
    giveaway = db.giveaways.find_one({"_id": parse_oid(giveaway_id, "giveaway_id")})
    if not giveaway:
        api_error(404, "GIVEAWAY_NOT_FOUND", "Giveaway not found.")
    now = utcnow()
    update: dict[str, Any] = {"updated_at": now}
    if payload.name is not None:
        update["name"] = clean_str(payload.name, 120)
    if payload.description is not None:
        update["description"] = clean_str(payload.description, 1000)
    if payload.prize_details is not None:
        update["prize_details"] = clean_str(payload.prize_details, 500)
    if payload.type is not None:
        if payload.type not in ("general", "third_cycle_loyalty"):
            api_error(422, "VALIDATION_ERROR", "Invalid giveaway type.", {"type": "Invalid type"})
        update["type"] = payload.type
    if payload.starts_at is not None:
        update["starts_at"] = parse_dt(payload.starts_at)
    if payload.ends_at is not None:
        update["ends_at"] = parse_dt(payload.ends_at)
    if payload.winners_count is not None:
        if payload.winners_count < 1 or payload.winners_count > 50:
            api_error(422, "VALIDATION_ERROR", "Winners count must be between 1 and 50.", {"winners_count": "Invalid"})
        update["winners_count"] = payload.winners_count
    if payload.status is not None:
        if payload.status == "published":
            api_error(422, "USE_PUBLISH", "Use the publish action to announce winners.", {"status": "Use publish"})
        if payload.status not in ("draft", "upcoming", "active", "closed"):
            api_error(422, "VALIDATION_ERROR", "Invalid giveaway status.", {"status": "Invalid"})
        if giveaway.get("status") == "published" and payload.status != "closed":
            api_error(409, "GIVEAWAY_PUBLISHED", "Published giveaways can only be archived.")
        update["status"] = payload.status
    starts_at = update.get("starts_at", giveaway.get("starts_at"))
    ends_at = update.get("ends_at", giveaway.get("ends_at"))
    if starts_at and ends_at and ends_at <= starts_at:
        api_error(422, "INVALID_DATES", "The end date must be after the start date.", {"ends_at": "Must be after the start date"})
    db.giveaways.update_one({"_id": giveaway["_id"]}, {"$set": update})
    log_admin(admin, "update_giveaway", "giveaway", giveaway["_id"], ", ".join(k for k in update if k != "updated_at"))
    return {"message": "Giveaway updated.", "giveaway": _giveaway_admin_payload(db.giveaways.find_one({"_id": giveaway["_id"]}))}


@router.delete("/giveaways/{giveaway_id}")
def delete_giveaway(giveaway_id: str, request: Request) -> dict[str, Any]:
    admin = require_admin(request)
    giveaway = db.giveaways.find_one({"_id": parse_oid(giveaway_id, "giveaway_id")})
    if not giveaway:
        api_error(404, "GIVEAWAY_NOT_FOUND", "Giveaway not found.")
    if giveaway.get("status") == "published" or db.giveaway_participants.count_documents({"giveaway_id": giveaway["_id"]}) > 0:
        api_error(409, "GIVEAWAY_IN_USE", "Giveaways with participants or published results cannot be deleted. Close them instead.")
    db.giveaways.delete_one({"_id": giveaway["_id"]})
    log_admin(admin, "delete_giveaway", "giveaway", giveaway["_id"], giveaway.get("name", ""))
    return {"message": "Giveaway deleted."}


@router.get("/giveaways/{giveaway_id}")
def giveaway_detail(giveaway_id: str, request: Request) -> dict[str, Any]:
    require_admin(request)
    giveaway = db.giveaways.find_one({"_id": parse_oid(giveaway_id, "giveaway_id")})
    if not giveaway:
        api_error(404, "GIVEAWAY_NOT_FOUND", "Giveaway not found.")
    participants = list(db.giveaway_participants.find({"giveaway_id": giveaway["_id"]}).sort("created_at", 1))
    payload = _giveaway_admin_payload(giveaway)
    payload["participants"] = [
        {
            "id": str(p["_id"]),
            "user_id": str(p["user_id"]),
            "user_name": p.get("user_name", ""),
            "user_email": p.get("user_email", ""),
            "status": p.get("status", "joined"),
            "eligibility_verified": bool(p.get("eligibility_verified")),
            "qualifying_cycles": int(p.get("qualifying_cycles", 0)),
            "is_winner": bool(p.get("is_winner")),
            "prize_allocated": p.get("prize_allocated", ""),
            "admin_approved": bool(p.get("admin_approved")),
            "joined_at": p.get("joined_at"),
        }
        for p in participants
    ]
    return {"giveaway": payload}


@router.patch("/giveaway-participants/{participant_id}")
def update_giveaway_participant(participant_id: str, payload: GiveawayParticipantIn, request: Request) -> dict[str, Any]:
    admin = require_admin(request)
    doc = db.giveaway_participants.find_one({"_id": parse_oid(participant_id, "participant_id")})
    if not doc:
        api_error(404, "PARTICIPANT_NOT_FOUND", "Giveaway participant not found.")
    update: dict[str, Any] = {"updated_at": utcnow()}
    if payload.eligibility_verified is not None:
        update["eligibility_verified"] = payload.eligibility_verified
        if not payload.eligibility_verified:
            update["is_winner"] = False
            update["status"] = "disqualified"
    if payload.status is not None:
        if payload.status not in ("joined", "eligible", "disqualified", "winner", "not_selected"):
            api_error(422, "VALIDATION_ERROR", "Invalid participant status.", {"status": "Invalid"})
        update["status"] = payload.status
        if payload.status == "disqualified":
            update["eligibility_verified"] = False
            update["is_winner"] = False
    if payload.prize_allocated is not None:
        update["prize_allocated"] = clean_str(payload.prize_allocated, 200)
    if payload.admin_approved is not None:
        update["admin_approved"] = payload.admin_approved
    db.giveaway_participants.update_one({"_id": doc["_id"]}, {"$set": update})
    log_admin(admin, "update_giveaway_participant", "giveaway_participant", doc["_id"], doc.get("user_email", ""))
    fresh = db.giveaway_participants.find_one({"_id": doc["_id"]})
    return {"message": "Participant updated.", "participant": {"id": str(fresh["_id"]), "user_id": str(fresh["user_id"]), "user_name": fresh.get("user_name", ""), "user_email": fresh.get("user_email", ""), "status": fresh.get("status", "joined"), "eligibility_verified": bool(fresh.get("eligibility_verified")), "qualifying_cycles": int(fresh.get("qualifying_cycles", 0)), "is_winner": bool(fresh.get("is_winner")), "prize_allocated": fresh.get("prize_allocated", ""), "admin_approved": bool(fresh.get("admin_approved")), "joined_at": fresh.get("joined_at")}}


@router.post("/giveaways/{giveaway_id}/winners")
def set_giveaway_winners(giveaway_id: str, payload: GiveawayWinnersIn, request: Request) -> dict[str, Any]:
    admin = require_admin(request)
    giveaway = db.giveaways.find_one({"_id": parse_oid(giveaway_id, "giveaway_id")})
    if not giveaway:
        api_error(404, "GIVEAWAY_NOT_FOUND", "Giveaway not found.")
    if giveaway.get("status") == "published":
        api_error(409, "GIVEAWAY_PUBLISHED", "Winners for a published giveaway cannot be changed.")
    ids = [parse_oid(pid, "participant_ids") for pid in payload.participant_ids]
    limit = int(giveaway.get("winners_count", 3))
    if len(ids) > limit:
        api_error(422, "TOO_MANY_WINNERS", f"Select up to {limit} winners for this giveaway.", {"participant_ids": f"Maximum {limit} winners"})
    chosen = list(db.giveaway_participants.find({"giveaway_id": giveaway["_id"], "_id": {"$in": ids}}))
    if len(chosen) != len(set(ids)):
        api_error(422, "INVALID_WINNER", "Every selected winner must be a giveaway participant.")
    if any(not p.get("eligibility_verified") or p.get("status") == "disqualified" for p in chosen):
        api_error(422, "INVALID_WINNER", "All winners must have verified eligibility.")
    now = utcnow()
    db.giveaway_participants.update_many(
        {"giveaway_id": giveaway["_id"], "is_winner": True, "_id": {"$nin": ids}},
        {"$set": {"is_winner": False, "status": "joined", "updated_at": now}},
    )
    prize = clean_str(payload.prize_allocated or "", 200)
    for p in chosen:
        update: dict[str, Any] = {"is_winner": True, "status": "winner", "updated_at": now}
        if prize:
            update["prize_allocated"] = prize
        db.giveaway_participants.update_one({"_id": p["_id"]}, {"$set": update})
    log_admin(admin, "set_giveaway_winners", "giveaway", giveaway["_id"], f"{len(ids)} winner(s) selected")
    return {"message": "Giveaway winners updated.", "giveaway": _giveaway_admin_payload(db.giveaways.find_one({"_id": giveaway["_id"]}))}


@router.post("/giveaways/{giveaway_id}/publish")
def publish_giveaway(giveaway_id: str, request: Request) -> dict[str, Any]:
    admin = require_admin(request)
    giveaway = db.giveaways.find_one({"_id": parse_oid(giveaway_id, "giveaway_id")})
    if not giveaway:
        api_error(404, "GIVEAWAY_NOT_FOUND", "Giveaway not found.")
    if giveaway.get("status") == "published":
        api_error(409, "GIVEAWAY_PUBLISHED", "This giveaway was already published.")
    winners = list(db.giveaway_participants.find({"giveaway_id": giveaway["_id"], "is_winner": True}))
    if not winners:
        api_error(409, "WINNERS_REQUIRED", "Select at least one winner before announcing results.")
    now = utcnow()
    for p in winners:
        prize = p.get("prize_allocated") or giveaway.get("prize_details", "")
        send_email(
            p.get("user_email", ""),
            f"Congratulations — you won {giveaway.get('name')}",
            "giveaway_winner",
            "You're a giveaway winner",
            f"Congratulations! You were selected as a winner in the {giveaway.get('name')} giveaway. Our team will contact you to arrange your prize.",
            cta_label="View giveaways",
            cta_url=frontend_link("client-giveaways"),
            details=[("Giveaway", giveaway.get("name", "")), ("Prize", prize)],
            user_id=p["user_id"],
        )
        add_in_app(
            p["user_id"],
            "giveaway_winner",
            f"You won: {giveaway.get('name')}",
            f"Congratulations! You were selected as a winner. Prize: {prize}",
            frontend_link("client-giveaways"),
        )
    winner_ids = {p["_id"] for p in winners}
    for p in db.giveaway_participants.find({"giveaway_id": giveaway["_id"]}):
        if p["_id"] in winner_ids:
            db.giveaway_participants.update_one({"_id": p["_id"]}, {"$set": {"status": "winner", "updated_at": now}})
        else:
            db.giveaway_participants.update_one({"_id": p["_id"]}, {"$set": {"status": "not_selected", "updated_at": now}})
            add_in_app(
                p["user_id"],
                "giveaway_result",
                f"Results announced: {giveaway.get('name')}",
                "The giveaway has ended and winners have been announced. Thank you for participating.",
                frontend_link("client-giveaways"),
            )
    db.giveaways.update_one(
        {"_id": giveaway["_id"]}, {"$set": {"status": "published", "published_at": now, "updated_at": now}}
    )
    log_admin(admin, "publish_giveaway", "giveaway", giveaway["_id"], f"{giveaway.get('name')} — {len(winners)} winner(s)")
    return {"message": "Giveaway results published.", "giveaway": _giveaway_admin_payload(db.giveaways.find_one({"_id": giveaway["_id"]}))}


# ---------------------------------------------------------------- notifications & logs


@router.get("/notifications")
def admin_notifications(request: Request) -> dict[str, Any]:
    require_admin(request)
    limit = min(300, max(1, int(request.query_params.get("limit", "100") or 100)))
    query: dict[str, Any] = {"type": "email"}
    category = request.query_params.get("category")
    if category:
        query["category"] = category
    email_status = request.query_params.get("email_status")
    if email_status in ("sent", "failed", "logged", "pending"):
        query["email_status"] = email_status
    docs = list(db.notifications.find(query).sort("created_at", -1).limit(limit))
    return {
        "items": [notification_public(d) for d in docs],
        "counts": {
            "sent": db.notifications.count_documents({"type": "email", "email_status": "sent"}),
            "failed": db.notifications.count_documents({"type": "email", "email_status": "failed"}),
            "logged": db.notifications.count_documents({"type": "email", "email_status": "logged"}),
        },
    }


@router.get("/email-status")
def admin_email_status(request: Request) -> dict[str, Any]:
    require_admin(request)
    force = request.query_params.get("refresh") == "1"
    config = email_config_status()
    domains = resend_domain_status(force=force) if config["mode"] == "resend" else {"available": False, "reason": None, "domains": []}
    clients = {"realm": "client", "role": "user"}
    return {
        "config": config,
        "delivery": email_delivery_summary(),
        "verification_stats": {
            "accounts": db.users.count_documents(clients),
            "verified": db.users.count_documents({**clients, "is_verified": True}),
            "unverified": db.users.count_documents({**clients, "is_verified": {"$ne": True}}),
            "verification_emails_accepted": db.notifications.count_documents({"type": "email", "category": "email_verification", "email_status": "sent"}),
            "verification_emails_failed": db.notifications.count_documents({"type": "email", "category": "email_verification", "email_status": "failed"}),
        },
        "domains": domains.get("domains", []),
        "provider_available": domains.get("available", False),
        "provider_reason": domains.get("reason"),
        "recent_failures": [
            notification_public(d)
            for d in db.notifications.find({"type": "email", "email_status": "failed"}).sort("created_at", -1).limit(10)
        ],
    }


@router.get("/contact-messages")
def contact_messages(request: Request) -> dict[str, Any]:
    require_admin(request)
    limit = min(200, max(1, int(request.query_params.get("limit", "100") or 100)))
    docs = list(db.contact_messages.find({}).sort("created_at", -1).limit(limit))
    return {
        "items": [
            {
                "id": str(d["_id"]),
                "full_name": d.get("full_name", ""),
                "email": d.get("email", ""),
                "subject": d.get("subject", ""),
                "message": d.get("message", ""),
                "status": d.get("status", "new"),
                "created_at": d.get("created_at"),
            }
            for d in docs
        ]
    }


@router.get("/activity-logs")
def activity_logs(request: Request) -> dict[str, Any]:
    require_admin(request)
    page, limit = _paged(request)
    total = db.admin_activity_logs.count_documents({})
    docs = list(db.admin_activity_logs.find({}).sort("created_at", -1).skip((page - 1) * limit).limit(limit))
    return {
        "items": [
            {
                "id": str(d["_id"]),
                "admin_name": d.get("admin_name", ""),
                "admin_email": d.get("admin_email", ""),
                "action": d.get("action", ""),
                "target_type": d.get("target_type", ""),
                "target_id": d.get("target_id", ""),
                "details": d.get("details", ""),
                "status": d.get("status", "success"),
                "created_at": d.get("created_at"),
            }
            for d in docs
        ],
        "total": total,
        "page": page,
        "limit": limit,
        "pages": max(1, (total + limit - 1) // limit),
    }


# ---------------------------------------------------------------- content & settings


def _content_item(doc: dict[str, Any]) -> dict[str, Any]:
    data = serialize({k: v for k, v in doc.items() if k != "_id"})
    data["id"] = str(doc["_id"])
    return data


@router.get("/content/{kind}")
def admin_content_list(kind: str, request: Request) -> dict[str, Any]:
    require_admin(request)
    conf = _content_conf(kind)
    items = list(db[conf["collection"]].find({}).sort(conf["sort"]))
    return {"items": [_content_item(i) for i in items], "kind": kind}


@router.post("/content/{kind}", status_code=201)
def admin_content_create(kind: str, request: Request, payload: dict[str, Any]) -> dict[str, Any]:
    admin = require_admin(request)
    conf = _content_conf(kind)
    data = _clean_content(kind, payload or {})
    now = utcnow()
    data.update({"created_at": now, "updated_at": now})
    if kind == "faqs" and "order" not in data:
        data["order"] = db.faqs.count_documents({}) + 1
    result = db[conf["collection"]].insert_one(data)
    log_admin(admin, f"create_{kind}", kind, result.inserted_id, data.get("name") or data.get("question", ""))
    return {"message": "Created.", "item": _content_item(db[conf["collection"]].find_one({"_id": result.inserted_id}))}


@router.patch("/content/{kind}/{item_id}")
def admin_content_update(kind: str, item_id: str, request: Request, payload: dict[str, Any]) -> dict[str, Any]:
    admin = require_admin(request)
    conf = _content_conf(kind)
    oid = parse_oid(item_id, "item_id")
    existing = db[conf["collection"]].find_one({"_id": oid})
    if not existing:
        api_error(404, "NOT_FOUND", "Item not found.")
    data = _clean_content(kind, payload or {}, partial=True)
    data["updated_at"] = utcnow()
    db[conf["collection"]].update_one({"_id": oid}, {"$set": data})
    log_admin(admin, f"update_{kind}", kind, oid, data.get("name") or data.get("question", ""))
    return {"message": "Updated.", "item": _content_item(db[conf["collection"]].find_one({"_id": oid}))}


@router.delete("/content/{kind}/{item_id}")
def admin_content_delete(kind: str, item_id: str, request: Request) -> dict[str, Any]:
    admin = require_admin(request)
    conf = _content_conf(kind)
    oid = parse_oid(item_id, "item_id")
    existing = db[conf["collection"]].find_one({"_id": oid})
    if not existing:
        api_error(404, "NOT_FOUND", "Item not found.")
    db[conf["collection"]].delete_one({"_id": oid})
    log_admin(admin, f"delete_{kind}", kind, oid, existing.get("name") or existing.get("question", ""))
    return {"message": "Deleted."}


@router.get("/settings")
def admin_settings_get(request: Request) -> dict[str, Any]:
    require_admin(request)
    docs = list(db.settings.find({}))
    return {
        "settings": {d["_id"]: d.get("value", "") for d in docs},
        "updated_at": max((d.get("updated_at") for d in docs if d.get("updated_at")), default=None),
    }


@router.put("/settings")
def admin_settings_put(request: Request, payload: dict[str, Any]) -> dict[str, Any]:
    admin = require_admin(request)
    incoming = payload.get("settings") if isinstance(payload.get("settings"), dict) else payload
    if not isinstance(incoming, dict) or not incoming:
        api_error(422, "VALIDATION_ERROR", "No settings provided.")
    now = utcnow()
    changed = []
    for key, value in list(incoming.items())[:50]:
        clean_key = clean_str(key, 64)
        if not re.match(r"^[a-z0-9_]+$", clean_key):
            continue
        db.settings.update_one(
            {"_id": clean_key},
            {"$set": {"value": clean_str(value, 2000), "updated_at": now}},
            upsert=True,
        )
        changed.append(clean_key)
    log_admin(admin, "update_settings", "settings", "global", ", ".join(changed))
    docs = list(db.settings.find({}))
    return {"message": "Settings saved.", "settings": {d["_id"]: d.get("value", "") for d in docs}}
