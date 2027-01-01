from typing import Any

from .utils import serialize

ROUND_STATUS_LABELS = {
    "in_progress": "In Progress",
    "eligible": "Eligible",
    "under_admin_review": "Under Admin Review",
    "approved": "Approved",
    "account_assigned": "Account Assigned",
    "completed": "Completed",
}

ALLOCATION_STATUS_LABELS = {
    "eligible": "Eligible",
    "under_admin_review": "Under Admin Review",
    "approved": "Approved",
    "account_assigned": "Account Assigned",
    "completed": "Completed",
}


def package_public(pkg: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(pkg["_id"]),
        "slug": pkg.get("slug"),
        "name": pkg.get("name"),
        "price": pkg.get("price"),
        "price_cents": pkg.get("price_cents"),
        "opportunity_value": pkg.get("opportunity_value"),
        "opportunity_label": pkg.get("opportunity_label"),
        "min_participants": pkg.get("min_participants", 25),
        "winners_per_cycle": pkg.get("winners_per_cycle", 3),
        "description": pkg.get("description", ""),
        "status": pkg.get("status", "active"),
        "created_at": pkg.get("created_at"),
        "updated_at": pkg.get("updated_at"),
    }


def cycle_public(cycle: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(cycle["_id"]),
        "package_id": str(cycle["package_id"]),
        "package_name": cycle.get("package_name", ""),
        "name": cycle.get("name", ""),
        "cycle_number": cycle.get("cycle_number", 1),
        "starts_at": cycle.get("starts_at"),
        "ends_at": cycle.get("ends_at"),
        "status": cycle.get("status", "upcoming"),
        "payment_collection_open": bool(cycle.get("payment_collection_open")),
        "min_participants": cycle.get("min_participants", 25),
        "winners_per_cycle": cycle.get("winners_per_cycle", 3),
        "created_at": cycle.get("created_at"),
        "activated_at": cycle.get("activated_at"),
        "completed_at": cycle.get("completed_at"),
    }


def interest_public(interest: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(interest["_id"]),
        "package_id": str(interest["package_id"]),
        "package_name": interest.get("package_name", ""),
        "cycle_id": str(interest["cycle_id"]),
        "cycle_name": interest.get("cycle_name", ""),
        "status": interest.get("status", "interested"),
        "created_at": interest.get("created_at"),
        "updated_at": interest.get("updated_at"),
    }


def payment_public(payment: dict[str, Any], include_user: bool = False) -> dict[str, Any]:
    proof = payment.get("proof")
    data = {
        "id": str(payment["_id"]),
        "reference": payment.get("reference", ""),
        "user_id": str(payment.get("user_id")) if payment.get("user_id") else None,
        "user_name": payment.get("user_name", ""),
        "user_email": payment.get("user_email", ""),
        "package_id": str(payment.get("package_id")) if payment.get("package_id") else None,
        "package_name": payment.get("package_name", ""),
        "cycle_id": str(payment.get("cycle_id")) if payment.get("cycle_id") else None,
        "cycle_name": payment.get("cycle_name", ""),
        "amount": payment.get("amount"),
        "amount_cents": payment.get("amount_cents"),
        "currency": payment.get("currency", "USD"),
        "method": payment.get("method", ""),
        "transaction_id": payment.get("transaction_id", ""),
        "note": payment.get("note", ""),
        "status": payment.get("status", "pending"),
        "admin_note": payment.get("admin_note", ""),
        "reviewed_by": payment.get("reviewed_by_name"),
        "reviewed_at": payment.get("reviewed_at"),
        "created_at": payment.get("created_at"),
        "updated_at": payment.get("updated_at"),
        "proof": {
            "has_proof": bool(proof),
            "content_type": proof.get("content_type") if proof else None,
            "size": proof.get("size") if proof else None,
            "filename": proof.get("filename") if proof else None,
            "url": f"/api/files/proofs/{payment['_id']}" if proof else None,
        },
    }
    if include_user:
        data["user"] = {
            "id": str(payment.get("user_id")) if payment.get("user_id") else None,
            "full_name": payment.get("user_name", ""),
            "email": payment.get("user_email", ""),
        }
    return data


def participant_public(p: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(p["_id"]),
        "user_id": str(p["user_id"]),
        "user_name": p.get("user_name", ""),
        "user_email": p.get("user_email", ""),
        "package_id": str(p["package_id"]),
        "package_name": p.get("package_name", ""),
        "cycle_id": str(p["cycle_id"]),
        "cycle_name": p.get("cycle_name", ""),
        "payment_id": str(p.get("payment_id")) if p.get("payment_id") else None,
        "payment_reference": p.get("reference", ""),
        "status": p.get("status", "confirmed"),
        "result": p.get("result", "pending"),
        "is_winner": bool(p.get("is_winner")),
        "confirmed_at": p.get("confirmed_at"),
        "completed_at": p.get("completed_at"),
        "created_at": p.get("created_at"),
    }


def allocation_public(a: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(a["_id"]),
        "user_id": str(a["user_id"]),
        "user_name": a.get("user_name", ""),
        "user_email": a.get("user_email", ""),
        "package_id": str(a["package_id"]),
        "package_name": a.get("package_name", ""),
        "eligible_rounds": a.get("eligible_rounds", 5),
        "status": a.get("status", "eligible"),
        "status_label": ALLOCATION_STATUS_LABELS.get(a.get("status", "eligible"), "Eligible"),
        "account_provider": a.get("account_provider") or a.get("account_type") or "",
        "account_type": a.get("account_type", ""),
        "account_size": a.get("account_size", ""),
        "delivery_status": a.get("delivery_status", ""),
        "admin_note": a.get("admin_note", ""),
        "verified_by_name": a.get("verified_by_name"),
        "approved_at": a.get("approved_at"),
        "assigned_at": a.get("assigned_at"),
        "completed_at": a.get("completed_at"),
        "history": a.get("history", []),
        "created_at": a.get("created_at"),
        "updated_at": a.get("updated_at"),
    }


def round_public(progress: dict[str, Any], package_name: str, allocation: dict[str, Any] | None = None) -> dict[str, Any]:
    eligible = int(progress.get("eligible_rounds", 0))
    remaining = max(0, 5 - eligible)
    status = progress.get("status", "in_progress")
    if status == "not_eligible":
        status = "in_progress"
    return {
        "id": str(progress["_id"]),
        "user_id": str(progress["user_id"]),
        "user_name": progress.get("user_name", ""),
        "user_email": progress.get("user_email", ""),
        "package_id": str(progress["package_id"]),
        "package_name": package_name,
        "eligible_rounds": eligible,
        "remaining_rounds": remaining,
        "required_rounds": 5,
        "status": status,
        "status_label": ROUND_STATUS_LABELS.get(status, "In Progress"),
        "history": progress.get("history", []),
        "eligibility_recorded_at": progress.get("eligibility_recorded_at"),
        "allocation": allocation_public(allocation) if allocation else None,
        "created_at": progress.get("created_at"),
        "updated_at": progress.get("updated_at"),
    }


def giveaway_effective_status(giveaway: dict[str, Any], now=None) -> str:
    from .utils import utcnow

    now = now or utcnow()
    status = giveaway.get("status", "draft")
    if status == "active" and giveaway.get("ends_at") and giveaway["ends_at"] < now:
        return "closed"
    if status == "upcoming" and giveaway.get("starts_at") and giveaway["starts_at"] <= now and (not giveaway.get("ends_at") or giveaway["ends_at"] >= now):
        return "active"
    return status


def giveaway_public(giveaway: dict[str, Any], now=None) -> dict[str, Any]:
    effective = giveaway_effective_status(giveaway, now)
    data = serialize({k: v for k, v in giveaway.items() if k != "_id"})
    data["id"] = str(giveaway["_id"])
    data["effective_status"] = effective
    data["status"] = effective
    data["participants_count"] = giveaway.get("participants_count", 0)
    return data


def notification_public(n: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(n["_id"]),
        "audience": n.get("audience", "user"),
        "category": n.get("category", ""),
        "title": n.get("title", ""),
        "body": n.get("body", ""),
        "link": n.get("link"),
        "type": n.get("type", "in_app"),
        "status": n.get("status", "unread"),
        "email_status": n.get("email_status"),
        "email_error": n.get("email_error"),
        "email_provider": n.get("provider"),
        "sender": n.get("sender"),
        "to": n.get("to"),
        "read_at": n.get("read_at"),
        "created_at": n.get("created_at"),
    }
