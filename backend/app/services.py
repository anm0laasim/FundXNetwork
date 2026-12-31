import logging
from typing import Any

from bson import ObjectId

from .config import settings
from .db import db, get_current_cycle
from .email_service import add_in_app, notify_admins, send_email
from .serializers import cycle_public, giveaway_effective_status, package_public
from .utils import api_error, utcnow

log = logging.getLogger("fundx.services")


def _is_local_base(url: str) -> bool:
    host = url.split("://", 1)[-1].split("/", 1)[0].split(":", 1)[0].lower()
    return host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"}


def _hostname(value: str) -> str:
    host = (value or "").strip().split("://", 1)[-1].split("/", 1)[0].split("?", 1)[0]
    if "@" in host:
        host = host.rsplit("@", 1)[-1]
    if host.startswith("["):
        return host.split("]", 1)[0].lower() + "]"
    return host.split(":", 1)[0].strip().lower()


def frontend_base(request: Any | None = None) -> str:
    """Base URL for links in emails.

    Uses the host the visitor is actually browsing so links keep working on
    preview and production domains, but only when the browser sent an Origin
    that matches the request host (or when no cross-site Origin is present),
    which keeps forged host headers from redirecting links elsewhere.
    """
    configured = settings.frontend_url
    if request is None:
        return configured
    origin = (request.headers.get("origin") or "").strip().rstrip("/")
    forwarded_host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "").split(",")[0].strip()
    request_host = _hostname(forwarded_host)
    if origin.startswith(("http://", "https://")) and request_host and _hostname(origin) == request_host:
        return origin
    if not origin and request_host:
        proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "https").split(",")[0].strip().lower()
        if proto not in {"http", "https"}:
            proto = "https"
        return f"{proto}://{forwarded_host}"
    return configured


def frontend_link(fragment: str, request: Any | None = None) -> str:
    return f"{frontend_base(request)}/fundx.html#{fragment.lstrip('#')}"


def log_admin(admin: dict[str, Any], action: str, target_type: str, target_id: Any, details: str = "") -> None:
    db.admin_activity_logs.insert_one(
        {
            "admin_id": admin["_id"],
            "admin_name": admin.get("full_name", ""),
            "admin_email": admin.get("email", ""),
            "action": action,
            "target_type": target_type,
            "target_id": str(target_id) if target_id is not None else "",
            "details": details[:500],
            "status": "success",
            "created_at": utcnow(),
        }
    )


def interest_count(package_id: ObjectId, cycle_id: ObjectId) -> int:
    return db.package_interests.count_documents({"package_id": package_id, "cycle_id": cycle_id, "active": True})


def confirmed_count(cycle_id: ObjectId) -> int:
    return db.cycle_participants.count_documents({"cycle_id": cycle_id, "status": {"$in": ["confirmed", "completed"]}})


def package_cycle_summary(package: dict[str, Any]) -> dict[str, Any]:
    cycle = get_current_cycle(package["_id"])
    payload: dict[str, Any] = {
        "package": package_public(package),
        "cycle": cycle_public(cycle) if cycle else None,
        "interest_count": 0,
        "confirmed_count": 0,
        "min_required": package.get("min_participants", 25),
        "remaining": package.get("min_participants", 25),
        "threshold_reached": False,
        "payment_collection_open": bool(cycle and cycle.get("payment_collection_open")),
        "stage": "no_cycle",
    }
    if cycle:
        total = interest_count(package["_id"], cycle["_id"])
        min_req = package.get("min_participants", cycle.get("min_participants", 25))
        payload.update(
            {
                "interest_count": total,
                "confirmed_count": confirmed_count(cycle["_id"]),
                "min_required": min_req,
                "remaining": max(0, min_req - total),
                "threshold_reached": total >= min_req,
                "payment_collection_open": bool(cycle.get("payment_collection_open")),
            }
        )
        if cycle.get("payment_collection_open"):
            payload["stage"] = "payment_open"
        elif total >= min_req:
            payload["stage"] = "threshold_reached"
        elif cycle.get("status") == "active":
            payload["stage"] = "collecting"
        else:
            payload["stage"] = "upcoming"
    return payload


def ensure_round_progress(user: dict[str, Any], package: dict[str, Any]) -> dict[str, Any]:
    now = utcnow()
    db.round_progress.update_one(
        {"user_id": user["_id"], "package_id": package["_id"]},
        {
            "$setOnInsert": {
                "user_id": user["_id"],
                "user_name": user.get("full_name", ""),
                "user_email": user.get("email", ""),
                "package_id": package["_id"],
                "eligible_rounds": 0,
                "status": "in_progress",
                "history": [],
                "eligibility_recorded_at": None,
                "created_at": now,
                "updated_at": now,
            }
        },
        upsert=True,
    )
    return db.round_progress.find_one({"user_id": user["_id"], "package_id": package["_id"]})


def _grant_five_round_eligibility(user: dict[str, Any], package: dict[str, Any], progress: dict[str, Any], cycle: dict[str, Any]) -> dict[str, Any]:
    now = utcnow()
    db.round_progress.update_one(
        {"_id": progress["_id"]},
        {"$set": {"status": "eligible", "eligibility_recorded_at": now, "updated_at": now}},
    )
    existing = db.account_allocations.find_one({"user_id": user["_id"], "package_id": package["_id"]})
    if not existing:
        db.account_allocations.insert_one(
            {
                "user_id": user["_id"],
                "user_name": user.get("full_name", ""),
                "user_email": user.get("email", ""),
                "package_id": package["_id"],
                "package_name": package.get("name", ""),
                "eligible_rounds": progress.get("eligible_rounds", 5),
                "status": "eligible",
                "account_provider": "",
                "account_type": "",
                "account_size": "",
                "delivery_status": "",
                "admin_note": "",
                "verified_by": None,
                "verified_by_name": None,
                "approved_at": None,
                "assigned_at": None,
                "completed_at": None,
                "history": progress.get("history", []),
                "trigger_cycle_id": str(cycle["_id"]),
                "trigger_cycle_name": cycle.get("name", ""),
                "created_at": now,
                "updated_at": now,
            }
        )

    title = "Five-round benefit eligibility confirmed"
    intro = (
        f"You have completed five eligible unsuccessful rounds on the {package.get('name')} package. "
        "Our team will now verify your eligibility and guide you through the funded account allocation process."
    )
    details = [
        ("Package", package.get("name", "")),
        ("Eligible rounds", "5 of 5"),
        ("Benefit", "Funded account allocation review"),
    ]
    if user.get("email"):
        send_email(
            user["email"],
            "You're eligible for the five-round benefit",
            "five_round_eligibility",
            title,
            intro,
            cta_label="View your progress",
            cta_url=frontend_link("client-five-round-progress"),
            details=details,
            user_id=user["_id"],
        )
    add_in_app(user["_id"], "five_round_eligibility", title, intro, frontend_link("client-five-round-progress"))
    notify_admins(
        "five_round_eligibility",
        "New five-round eligibility",
        f"{user.get('full_name', 'A member')} reached 5 eligible rounds on the {package.get('name')} package.",
        frontend_link("admin-five-round-benefit"),
    )
    return {
        "user_id": str(user["_id"]),
        "user_name": user.get("full_name", ""),
        "user_email": user.get("email", ""),
        "package_name": package.get("name", ""),
    }


def record_loyalty_cycle(user: dict[str, Any], cycle: dict[str, Any], package: dict[str, Any] | None) -> bool:
    """Track a completed qualifying cycle for third-cycle loyalty. Returns True when newly eligible."""
    now = utcnow()
    entry = {
        "cycle_id": str(cycle["_id"]),
        "cycle_name": cycle.get("name", ""),
        "package_id": str(cycle["package_id"]),
        "package_name": (package or {}).get("name", cycle.get("package_name", "")),
        "recorded_at": now,
    }
    doc = db.loyalty.find_one({"user_id": user["_id"]})
    if not doc:
        db.loyalty.insert_one(
            {
                "user_id": user["_id"],
                "user_name": user.get("full_name", ""),
                "user_email": user.get("email", ""),
                "qualifying_cycles": [],
                "qualifying_cycles_count": 0,
                "third_cycle_eligible": False,
                "third_cycle_eligible_at": None,
                "created_at": now,
                "updated_at": now,
            }
        )
        doc = db.loyalty.find_one({"user_id": user["_id"]})
    existing_cycles = doc.get("qualifying_cycles", [])
    if any(c.get("cycle_id") == entry["cycle_id"] for c in existing_cycles):
        return False
    cycles_list = existing_cycles + [entry]
    newly_eligible = len(cycles_list) >= 3 and not doc.get("third_cycle_eligible")
    update: dict[str, Any] = {
        "user_name": user.get("full_name", ""),
        "user_email": user.get("email", ""),
        "qualifying_cycles": cycles_list,
        "qualifying_cycles_count": len(cycles_list),
        "updated_at": now,
    }
    if newly_eligible:
        update["third_cycle_eligible"] = True
        update["third_cycle_eligible_at"] = now
    db.loyalty.update_one({"_id": doc["_id"]}, {"$set": update})
    if newly_eligible:
        add_in_app(
            user["_id"],
            "giveaway",
            "Third-cycle loyalty eligibility unlocked",
            "You completed three qualifying cycles. You can now enter the Third-Cycle Loyalty Giveaway.",
            frontend_link("client-giveaways"),
        )
        notify_admins(
            "loyalty",
            "Third-cycle loyalty eligibility unlocked",
            f"{user.get('full_name', 'A member')} completed three qualifying cycles.",
            frontend_link("admin-giveaways"),
        )
    return newly_eligible


def notify_cycle_activation(cycle: dict[str, Any]) -> int:
    package = db.packages.find_one({"_id": cycle["package_id"]})
    pkg_name = (package or {}).get("name", cycle.get("package_name", ""))
    recipient_ids: set[ObjectId] = set()
    for doc in db.package_interests.find({"package_id": cycle["package_id"]}, {"user_id": 1}):
        recipient_ids.add(doc["user_id"])
    for doc in db.cycle_participants.find({"package_id": cycle["package_id"]}, {"user_id": 1}):
        recipient_ids.add(doc["user_id"])
    users = list(db.users.find({"_id": {"$in": list(recipient_ids)}, "is_verified": True, "status": "active", "role": "user"}))
    for user in users:
        send_email(
            user["email"],
            f"New giveaway cycle opened — {pkg_name} {cycle.get('name', '')}".strip(),
            "cycle_activation",
            "A new cycle is now active",
            f"{cycle.get('name', 'A new cycle')} for the {pkg_name} package is now open for entries.",
            cta_label="View packages",
            cta_url=frontend_link("client-packages"),
            details=[
                ("Package", pkg_name),
                ("Cycle", cycle.get("name", "")),
                ("Ends", str(cycle.get("ends_at"))),
            ],
            user_id=user["_id"],
        )
        add_in_app(
            user["_id"],
            "cycle_activation",
            f"New cycle opened: {pkg_name} {cycle.get('name', '')}",
            "A new giveaway cycle is now active. Show interest or submit your payment if collection is open.",
            frontend_link("client-packages"),
        )
    return len(users)


def complete_cycle(cycle: dict[str, Any], admin: dict[str, Any], notes: str = "") -> dict[str, Any]:
    now = utcnow()
    if cycle.get("status") != "active":
        api_error(409, "CYCLE_NOT_ACTIVE", "Only an active cycle can be completed.")
    package = db.packages.find_one({"_id": cycle["package_id"]})
    if not package:
        api_error(404, "PACKAGE_NOT_FOUND", "The package for this cycle no longer exists.")

    participants = list(db.cycle_participants.find({"cycle_id": cycle["_id"], "status": "confirmed"}))
    winners = [p for p in participants if p.get("is_winner")]
    if participants and not winners:
        api_error(409, "WINNERS_REQUIRED", "Select the cycle winners before completing the cycle.")

    newly_eligible: list[dict[str, Any]] = []
    third_cycle_new: list[dict[str, Any]] = []

    for p in participants:
        is_winner = bool(p.get("is_winner"))
        result = "won" if is_winner else "not_won"
        db.cycle_participants.update_one(
            {"_id": p["_id"]},
            {"$set": {"status": "completed", "result": result, "completed_at": now, "updated_at": now}},
        )
        user = db.users.find_one({"_id": p["user_id"]})
        if not user:
            continue
        progress = ensure_round_progress(user, package)
        history_entry = {
            "cycle_id": str(cycle["_id"]),
            "cycle_name": cycle.get("name", ""),
            "package_id": str(cycle["package_id"]),
            "result": result,
            "counted": not is_winner,
            "recorded_at": now,
        }
        update: dict[str, Any] = {"$push": {"history": history_entry}, "$set": {"updated_at": now}}
        if not is_winner:
            update["$inc"] = {"eligible_rounds": 1}
        db.round_progress.update_one({"_id": progress["_id"]}, update)
        progress = db.round_progress.find_one({"_id": progress["_id"]})
        if not is_winner and int(progress.get("eligible_rounds", 0)) >= 5 and progress.get("status") == "in_progress":
            newly_eligible.append(_grant_five_round_eligibility(user, package, progress, cycle))
        if record_loyalty_cycle(user, cycle, package):
            third_cycle_new.append({"user_id": str(user["_id"]), "user_name": user.get("full_name", "")})

        progress_now = db.round_progress.find_one({"_id": progress["_id"]})
        eligible_rounds = int((progress_now or {}).get("eligible_rounds", 0))
        if is_winner:
            title = f"Congratulations — you won the {package.get('name')} cycle"
            intro = (
                f"Your entry was selected as a winner in {cycle.get('name')} for the {package.get('name')} package. "
                "Our team will contact you about your account opportunity."
            )
            details = [("Package", package.get("name", "")), ("Cycle", cycle.get("name", "")), ("Result", "Winner")]
            category = "cycle_winner"
        else:
            title = f"{cycle.get('name')} completed — {package.get('name')} package"
            intro = (
                f"The {cycle.get('name')} cycle for the {package.get('name')} package has been completed. "
                f"Your entry was not selected this time. Your five-round progress is now {eligible_rounds} of 5 eligible rounds."
            )
            details = [
                ("Package", package.get("name", "")),
                ("Cycle", cycle.get("name", "")),
                ("Result", "Not selected"),
                ("Eligible rounds", f"{eligible_rounds} / 5"),
            ]
            category = "cycle_completion"
        if user.get("email"):
            send_email(
                user["email"],
                title,
                category,
                title,
                intro,
                cta_label="View your dashboard",
                cta_url=frontend_link("client-five-round-progress"),
                details=details,
                user_id=user["_id"],
            )
        add_in_app(user["_id"], category, title, intro, frontend_link("client-five-round-progress"))

    db.cycles.update_one(
        {"_id": cycle["_id"]},
        {
            "$set": {
                "status": "completed",
                "completed_at": now,
                "completed_by": admin["_id"],
                "completed_by_name": admin.get("full_name", ""),
                "completion_notes": notes[:500],
                "updated_at": now,
            }
        },
    )
    log_admin(
        admin,
        "complete_cycle",
        "cycle",
        cycle["_id"],
        f"{cycle.get('name')} ({package.get('name')}): {len(participants)} participants, {len(winners)} winners",
    )
    return {
        "cycle_id": str(cycle["_id"]),
        "participants": len(participants),
        "winners": [{"user_id": str(w["user_id"]), "user_name": w.get("user_name", "")} for w in winners],
        "newly_eligible": newly_eligible,
        "third_cycle_newly_eligible": third_cycle_new,
        "completed_at": now,
    }


def giveaway_public_status(giveaway: dict[str, Any]) -> str:
    return giveaway_effective_status(giveaway)
