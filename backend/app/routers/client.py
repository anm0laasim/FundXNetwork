from typing import Any

from bson import ObjectId
from fastapi import APIRouter, File, Form, Request, Response, UploadFile
from pydantic import BaseModel, Field

from ..config import settings
from ..db import db, get_current_cycle
from ..email_service import add_in_app, notify_admins, send_email
from ..security import (
    get_current_user,
    hash_password,
    is_admin,
    issue_session,
    revoke_all_sessions,
    require_verified,
    user_public,
    validate_password,
    verify_password,
)
from ..serializers import (
    allocation_public,
    cycle_public,
    giveaway_effective_status,
    interest_public,
    participant_public,
    notification_public,
    payment_public,
    round_public,
)
from ..services import (
    frontend_link,
    interest_count,
    log_admin,
    package_cycle_summary,
)
from ..storage import save_proof
from ..utils import api_error, clean_str, new_reference, parse_oid, serialize, utcnow

router = APIRouter(tags=["client"])


class ProfileIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=80)
    discord_username: str | None = Field(default=None, max_length=80)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str
    confirm_password: str


def _package_client_view(user: dict[str, Any], summary: dict[str, Any]) -> dict[str, Any]:
    package = summary["package"]
    cycle = summary["cycle"]
    uid = user["_id"]
    view = {**summary}
    view["interest"] = None
    view["payment"] = None
    view["participation"] = None
    view["round"] = None
    view["can_show_interest"] = False
    view["can_pay"] = False
    view["interest_reason"] = ""
    view["payment_reason"] = ""

    if not cycle:
        view["interest_reason"] = "No open cycle for this package right now."
        return view

    interest = db.package_interests.find_one(
        {
            "user_id": uid,
            "package_id": ObjectId(package["id"]),
            "cycle_id": ObjectId(cycle["id"]),
            "active": True,
        }
    )
    if interest:
        view["interest"] = interest_public(interest)

    payment = db.payments.find_one(
        {
            "user_id": uid,
            "package_id": ObjectId(package["id"]),
            "cycle_id": ObjectId(cycle["id"]),
            "active": True,
        },
        sort=[("created_at", -1)],
    )
    if payment:
        view["payment"] = payment_public(payment)

    participation = db.cycle_participants.find_one(
        {"user_id": uid, "package_id": ObjectId(package["id"]), "cycle_id": ObjectId(cycle["id"])}
    )
    if participation:
        view["participation"] = participant_public(participation)

    progress = db.round_progress.find_one({"user_id": uid, "package_id": ObjectId(package["id"])})
    allocation = db.account_allocations.find_one({"user_id": uid, "package_id": ObjectId(package["id"])})
    if progress:
        view["round"] = round_public(progress, package["name"], allocation)

    cycle_open = cycle["status"] in ("active", "upcoming")
    if not cycle_open:
        view["interest_reason"] = "This cycle is not accepting new interest."
    elif interest:
        view["interest_reason"] = "Interest recorded for this cycle."
    else:
        view["can_show_interest"] = True

    if not cycle["payment_collection_open"]:
        view["payment_reason"] = "Payment collection is not open for this package yet."
    elif not interest:
        view["payment_reason"] = "Show interest first to unlock payment."
    elif payment and payment.get("status") in ("pending", "under_review", "approved"):
        view["payment_reason"] = f"Payment {payment.get('status', '').replace('_', ' ')}."
    elif participation:
        view["payment_reason"] = "Your entry is already confirmed for this cycle."
    else:
        view["can_pay"] = True
    return view


@router.get("/dashboard")
def dashboard(request: Request) -> dict[str, Any]:
    user = require_verified(request)
    uid = user["_id"]
    packages = list(db.packages.find({}).sort("price_cents", 1))
    summaries = [package_cycle_summary(p) for p in packages]
    package_views = [_package_client_view(user, s) for s in summaries]

    interests = list(db.package_interests.find({"user_id": uid}).sort("created_at", -1))
    payments = list(db.payments.find({"user_id": uid}).sort("created_at", -1))
    participations = list(db.cycle_participants.find({"user_id": uid}).sort("created_at", -1))
    progress_docs = list(db.round_progress.find({"user_id": uid}),)
    allocations = list(db.account_allocations.find({"user_id": uid}))
    loyalty = db.loyalty.find_one({"user_id": uid}) or {}
    giveaway_parts = list(db.giveaway_participants.find({"user_id": uid}).sort("created_at", -1))
    in_app = list(
        db.notifications.find({"audience": "user", "user_id": uid, "type": "in_app"}).sort("created_at", -1).limit(20)
    )
    unread = db.notifications.count_documents({"audience": "user", "user_id": uid, "type": "in_app", "status": "unread"})

    package_names = {str(p["_id"]): p.get("name", "") for p in packages}
    round_list = [
        round_public(
            progress,
            package_names.get(str(progress["package_id"]), progress.get("package_name", "")),
            next((a for a in allocations if a["package_id"] == progress["package_id"]), None),
        )
        for progress in progress_docs
    ]

    progress_by_package = {str(progress["package_id"]): progress for progress in progress_docs}
    for view in package_views:
        package_id = view["package"]["id"]
        if view["round"] is None and package_id in progress_by_package:
            view["round"] = round_public(
                progress_by_package[package_id],
                view["package"]["name"],
                next((a for a in allocations if str(a["package_id"]) == package_id), None),
            )

    completed_cycle_ids = {
        c["_id"] for c in db.cycles.find({"status": "completed"}, {"_id": 1})
    }
    latest_confirmed = None
    for p in participations:
        if p.get("status") in ("confirmed", "completed"):
            latest_confirmed = p
            break
    current_participant = None
    for view in package_views:
        if view["participation"] and view["cycle"] and view["cycle"]["status"] == "active":
            current_participant = view
            break

    wins_cycles = sum(1 for p in participations if p.get("result") == "won")
    wins_giveaways = sum(1 for g in giveaway_parts if g.get("is_winner"))
    active_interest_count = sum(1 for i in interests if i.get("active"))
    pending_payment = any(p.get("status") in ("pending", "under_review") for p in payments)

    if current_participant:
        participation_status = "Confirmed participant"
        active_package = current_participant["package"]["name"]
    elif pending_payment:
        participation_status = "Payment under verification"
        active_package = None
    elif active_interest_count:
        participation_status = "Interest submitted"
        active_package = None
    else:
        participation_status = "Not participating yet"
        active_package = None

    current_cycles = []
    next_cycle = None
    for view in package_views:
        cycle = view["cycle"]
        if not cycle:
            continue
        if cycle["status"] == "active":
            current_cycles.append(cycle)
        elif cycle["status"] == "upcoming" and (next_cycle is None or cycle["starts_at"] < next_cycle["starts_at"]):
            next_cycle = cycle
    if next_cycle is None:
        upcoming = db.cycles.find_one({"status": "upcoming"}, sort=[("starts_at", 1)])
        next_cycle = cycle_public(upcoming) if upcoming else None

    third_cycle = {
        "qualifying_cycles": int(loyalty.get("qualifying_cycles_count", 0)),
        "required_cycles": 3,
        "eligible": bool(loyalty.get("third_cycle_eligible")),
        "eligible_at": loyalty.get("third_cycle_eligible_at"),
        "cycles": loyalty.get("qualifying_cycles", []),
    }

    return {
        "profile": user_public(user),
        "account": {
            "active_package": active_package,
            "participation_status": participation_status,
            "total_packages": active_interest_count,
            "total_cycles_completed": sum(1 for p in participations if p.get("status") == "completed"),
            "total_eligible_rounds": sum(int(r.get("eligible_rounds", 0)) for r in progress_docs),
            "giveaway_participation_count": len(giveaway_parts),
            "payment_status": (payments[0].get("status") if payments else "No payments yet"),
            "total_wins": wins_cycles + wins_giveaways,
            "third_cycle": third_cycle,
        },
        "packages": package_views,
        "interests": [interest_public(i) for i in interests],
        "payments": [payment_public(p) for p in payments],
        "participations": [participant_public(p) for p in participations],
        "round_progress": round_list,
        "eligibility": [allocation_public(a) for a in allocations],
        "current_cycles": current_cycles,
        "next_cycle": next_cycle,
        "notifications": [notification_public(n) for n in in_app],
        "third_cycle": third_cycle,
        "stats": {
            "unread_notifications": unread,
            "completed_cycles": len(completed_cycle_ids),
            "giveaway_participations": len(giveaway_parts),
            "offers": sum(1 for v in package_views if v["can_pay"]),
        },
    }


@router.post("/packages/{package_id}/interest")
def submit_interest(package_id: str, request: Request) -> dict[str, Any]:
    user = require_verified(request)
    pid = parse_oid(package_id, "package_id")
    package = db.packages.find_one({"_id": pid, "status": "active"})
    if not package:
        api_error(404, "PACKAGE_NOT_FOUND", "Package not found.")
    cycle = get_current_cycle(pid)
    if not cycle or cycle.get("status") not in ("active", "upcoming"):
        api_error(409, "NO_ACTIVE_CYCLE", "There isn't an open cycle for this package right now. Please check back soon.")
    if db.package_interests.find_one({"user_id": user["_id"], "package_id": pid, "cycle_id": cycle["_id"], "active": True}):
        api_error(409, "ALREADY_INTERESTED", "You have already shown interest for this package in this cycle.")

    now = utcnow()
    doc = {
        "user_id": user["_id"],
        "user_name": user.get("full_name", ""),
        "user_email": user.get("email", ""),
        "package_id": pid,
        "package_name": package.get("name", ""),
        "cycle_id": cycle["_id"],
        "cycle_name": cycle.get("name", ""),
        "status": "interested",
        "active": True,
        "created_at": now,
        "updated_at": now,
    }
    try:
        db.package_interests.insert_one(doc)
    except Exception as exc:
        if exc.__class__.__name__ == "DuplicateKeyError":
            api_error(409, "ALREADY_INTERESTED", "You have already shown interest for this package in this cycle.")
        raise

    total = interest_count(pid, cycle["_id"])
    minimum = cycle.get("min_participants", package.get("min_participants", 25))
    send_email(
        user["email"],
        f"Interest recorded — {package.get('name')} package",
        "package_interest",
        f"Your interest for the {package.get('name')} package is recorded",
        f"You registered interest in the {package.get('name')} package for {cycle.get('name')}. "
        "You'll be notified when payment collection opens for this cycle.",
        cta_label="View your packages",
        cta_url=frontend_link("client-packages"),
        details=[
            ("Package", package.get("name", "")),
            ("Cycle", cycle.get("name", "")),
            ("Members interested", f"{total} / {minimum}"),
        ],
        user_id=user["_id"],
    )
    add_in_app(
        user["_id"],
        "package_interest",
        f"Interest recorded: {package.get('name')}",
        f"You are interested in the {package.get('name')} package for {cycle.get('name')} ({total}/{minimum} members interested).",
        frontend_link("client-packages"),
    )
    notify_admins(
        "package_interest",
        "New package interest",
        f"{user.get('full_name')} showed interest in {package.get('name')} ({cycle.get('name')}). {total}/{minimum} interested.",
        frontend_link("admin-package-interests"),
    )
    if total == minimum:
        notify_admins(
            "threshold_reached",
            "Minimum interest reached",
            f"{package.get('name')} {cycle.get('name')} reached {total} interested members. Payment collection can now be opened.",
            frontend_link("admin-cycles"),
        )

    summary = package_cycle_summary(package)
    view = _package_client_view(user, summary)
    return {"message": f"Your interest in {package.get('name')} is recorded.", "summary": summary, "package": view}


@router.get("/interests/me")
def my_interests(request: Request) -> dict[str, Any]:
    user = require_verified(request)
    items = list(db.package_interests.find({"user_id": user["_id"]}).sort("created_at", -1))
    return {"items": [interest_public(i) for i in items]}


@router.get("/payments/me")
def my_payments(request: Request) -> dict[str, Any]:
    user = require_verified(request)
    items = list(db.payments.find({"user_id": user["_id"]}).sort("created_at", -1))
    return {"items": [payment_public(p) for p in items]}


@router.get("/payments/{payment_id}")
def get_payment(payment_id: str, request: Request) -> dict[str, Any]:
    user = get_current_user(request)
    payment = db.payments.find_one({"_id": parse_oid(payment_id, "payment_id")})
    if not payment or (payment.get("user_id") != user["_id"] and not is_admin(user)):
        api_error(404, "PAYMENT_NOT_FOUND", "Payment not found.")
    return {"payment": payment_public(payment)}


@router.post("/payments")
async def submit_payment(
    request: Request,
    package_id: str = Form(...),
    method: str = Form(...),
    transaction_id: str = Form(...),
    note: str = Form(""),
    proof: UploadFile | None = File(None),
) -> dict[str, Any]:
    user = require_verified(request)
    pid = parse_oid(package_id, "package_id")
    package = db.packages.find_one({"_id": pid, "status": "active"})
    if not package:
        api_error(404, "PACKAGE_NOT_FOUND", "Package not found.")
    cycle = get_current_cycle(pid)
    if not cycle or cycle.get("status") != "active":
        api_error(409, "NO_ACTIVE_CYCLE", "There isn't an active cycle for this package right now.")
    if not cycle.get("payment_collection_open"):
        api_error(409, "PAYMENT_CLOSED", "Payment collection for this package is not open yet. Please wait for the admin to open it.")

    interest = db.package_interests.find_one(
        {"user_id": user["_id"], "package_id": pid, "cycle_id": cycle["_id"], "active": True}
    )
    if not interest:
        api_error(409, "INTEREST_REQUIRED", "Please show interest for this package before submitting a payment.")

    existing = db.payments.find_one(
        {
            "user_id": user["_id"],
            "package_id": pid,
            "cycle_id": cycle["_id"],
            "status": {"$in": ["pending", "under_review", "approved"]},
        }
    )
    if existing:
        api_error(409, "PAYMENT_EXISTS", "You already have a payment for this package in this cycle.")

    clean_method = clean_str(method, 60)
    clean_txid = clean_str(transaction_id, 120)
    clean_note = clean_str(note, 500)
    if len(clean_method) < 2:
        api_error(422, "VALIDATION_ERROR", "Select a payment method.", {"method": "Select a payment method"})
    if len(clean_txid) < 4:
        api_error(422, "VALIDATION_ERROR", "Enter a valid transaction ID.", {"transaction_id": "Enter the transaction ID"})
    if proof is None:
        api_error(422, "PROOF_REQUIRED", "Upload your payment screenshot or receipt.", {"proof": "Payment proof is required"})

    data = await proof.read(settings.max_upload_bytes + 1)
    proof_meta = save_proof(data, proof.content_type or "", proof.filename or "proof")

    now = utcnow()
    reference = new_reference()
    doc = {
        "reference": reference,
        "user_id": user["_id"],
        "user_name": user.get("full_name", ""),
        "user_email": user.get("email", ""),
        "package_id": pid,
        "package_name": package.get("name", ""),
        "cycle_id": cycle["_id"],
        "cycle_name": cycle.get("name", ""),
        "amount": package.get("price", 0),
        "amount_cents": package.get("price_cents", 0),
        "currency": "USD",
        "method": clean_method,
        "transaction_id": clean_txid,
        "note": clean_note,
        "proof": proof_meta,
        "status": "pending",
        "active": True,
        "admin_note": "",
        "reviewed_by": None,
        "reviewed_by_name": None,
        "reviewed_at": None,
        "created_at": now,
        "updated_at": now,
    }
    try:
        db.payments.insert_one(doc)
    except Exception as exc:
        if exc.__class__.__name__ == "DuplicateKeyError":
            api_error(409, "PAYMENT_EXISTS", "You already have a payment for this package in this cycle.")
        raise

    send_email(
        user["email"],
        f"Payment submitted — {reference}",
        "payment_submitted",
        "Payment submitted for verification",
        f"We received your payment for the {package.get('name')} package ({cycle.get('name')}). "
        "Your entry becomes confirmed only after our team manually verifies and approves the payment.",
        cta_label="View payment history",
        cta_url=frontend_link("client-payment-history"),
        details=[
            ("Reference", reference),
            ("Package", package.get("name", "")),
            ("Cycle", cycle.get("name", "")),
            ("Amount", f"${package.get('price', 0)}"),
            ("Method", clean_method),
        ],
        user_id=user["_id"],
    )
    add_in_app(
        user["_id"],
        "payment_submitted",
        f"Payment submitted — {reference}",
        f"Your ${package.get('price')} payment for {package.get('name')} is awaiting manual verification.",
        frontend_link("client-payment-history"),
    )
    notify_admins(
        "payment_submitted",
        "New payment awaiting verification",
        f"{user.get('full_name')} submitted ${package.get('price')} for {package.get('name')} ({reference}).",
        frontend_link("admin-payments"),
    )
    return {"message": "Payment submitted for verification.", "payment": payment_public(doc)}


@router.get("/rounds/me")
def my_rounds(request: Request) -> dict[str, Any]:
    user = require_verified(request)
    progress_docs = list(db.round_progress.find({"user_id": user["_id"]}))
    packages = {p["_id"]: p.get("name", "") for p in db.packages.find({})}
    allocations = list(db.account_allocations.find({"user_id": user["_id"]}))
    rounds = [
        round_public(
            progress,
            packages.get(progress["package_id"], ""),
            next((a for a in allocations if a["package_id"] == progress["package_id"]), None),
        )
        for progress in progress_docs
    ]
    loyalty = db.loyalty.find_one({"user_id": user["_id"]}) or {}
    return {
        "items": rounds,
        "eligibility": [allocation_public(a) for a in allocations],
        "third_cycle": {
            "qualifying_cycles": int(loyalty.get("qualifying_cycles_count", 0)),
            "required_cycles": 3,
            "eligible": bool(loyalty.get("third_cycle_eligible")),
            "cycles": loyalty.get("qualifying_cycles", []),
        },
    }


@router.post("/giveaways/{giveaway_id}/participate")
def participate_giveaway(giveaway_id: str, request: Request) -> dict[str, Any]:
    user = require_verified(request)
    giveaway = db.giveaways.find_one({"_id": parse_oid(giveaway_id, "giveaway_id")})
    if not giveaway:
        api_error(404, "GIVEAWAY_NOT_FOUND", "Giveaway not found.")
    if giveaway.get("status") != "active":
        api_error(409, "GIVEAWAY_CLOSED", "This giveaway isn't accepting entries right now.")
    now = utcnow()
    if giveaway.get("ends_at") and giveaway["ends_at"] < now:
        api_error(409, "GIVEAWAY_CLOSED", "This giveaway has ended.")
    if giveaway.get("starts_at") and giveaway["starts_at"] > now:
        api_error(409, "GIVEAWAY_NOT_STARTED", "This giveaway hasn't started yet.")

    loyalty = db.loyalty.find_one({"user_id": user["_id"]}) or {}
    if giveaway.get("type") == "third_cycle_loyalty":
        if not loyalty.get("third_cycle_eligible"):
            qualifying = int(loyalty.get("qualifying_cycles_count", 0))
            api_error(
                403,
                "NOT_ELIGIBLE",
                f"This giveaway is for third-cycle loyal members. You have completed {qualifying} of 3 qualifying cycles.",
            )
    if db.giveaway_participants.find_one({"giveaway_id": giveaway["_id"], "user_id": user["_id"]}):
        api_error(409, "ALREADY_JOINED", "You have already entered this giveaway.")

    doc = {
        "giveaway_id": giveaway["_id"],
        "giveaway_name": giveaway.get("name", ""),
        "user_id": user["_id"],
        "user_name": user.get("full_name", ""),
        "user_email": user.get("email", ""),
        "status": "joined",
        "eligibility_verified": True,
        "qualifying_cycles": int(loyalty.get("qualifying_cycles_count", 0)),
        "prize_allocated": "",
        "admin_approved": False,
        "is_winner": False,
        "joined_at": now,
        "created_at": now,
        "updated_at": now,
    }
    try:
        result = db.giveaway_participants.insert_one(doc)
    except Exception as exc:
        if exc.__class__.__name__ == "DuplicateKeyError":
            api_error(409, "ALREADY_JOINED", "You have already entered this giveaway.")
        raise
    doc["_id"] = result.inserted_id

    send_email(
        user["email"],
        f"Giveaway entry confirmed — {giveaway.get('name')}",
        "giveaway_participation",
        "You're entered in the giveaway",
        f"Your entry for the {giveaway.get('name')} giveaway is confirmed. Winners are selected manually by our team and announced after the giveaway closes.",
        cta_label="View giveaways",
        cta_url=frontend_link("client-giveaways"),
        details=[("Giveaway", giveaway.get("name", "")), ("Status", "Entry confirmed")],
        user_id=user["_id"],
    )
    add_in_app(
        user["_id"],
        "giveaway_participation",
        f"Entered: {giveaway.get('name')}",
        "Your giveaway entry is confirmed. Winners are announced after the giveaway closes.",
        frontend_link("client-giveaways"),
    )
    notify_admins(
        "giveaway_participation",
        "New giveaway entry",
        f"{user.get('full_name')} entered {giveaway.get('name')}.",
        frontend_link("admin-giveaways"),
    )
    return {"message": "Your giveaway entry is confirmed.", "participation_id": str(result.inserted_id)}


@router.get("/notifications/me")
def my_notifications(request: Request) -> dict[str, Any]:
    user = require_verified(request)
    items = list(
        db.notifications.find({"audience": "user", "user_id": user["_id"], "type": "in_app"}).sort("created_at", -1).limit(100)
    )
    unread = db.notifications.count_documents({"audience": "user", "user_id": user["_id"], "type": "in_app", "status": "unread"})
    return {"items": [notification_public(n) for n in items], "unread": unread}


@router.post("/notifications/read-all")
def read_all_notifications(request: Request) -> dict[str, Any]:
    user = require_verified(request)
    now = utcnow()
    db.notifications.update_many(
        {"audience": "user", "user_id": user["_id"], "type": "in_app", "status": "unread"},
        {"$set": {"status": "read", "read_at": now}},
    )
    return {"message": "All notifications marked as read."}


@router.post("/notifications/{notification_id}/read")
def read_notification(notification_id: str, request: Request) -> dict[str, Any]:
    user = require_verified(request)
    result = db.notifications.update_one(
        {"_id": parse_oid(notification_id, "notification_id"), "audience": "user", "user_id": user["_id"]},
        {"$set": {"status": "read", "read_at": utcnow()}},
    )
    if result.matched_count == 0:
        api_error(404, "NOTIFICATION_NOT_FOUND", "Notification not found.")
    return {"message": "Notification marked as read."}


@router.patch("/profile")
def update_profile(payload: ProfileIn, request: Request) -> dict[str, Any]:
    user = require_verified(request)
    update: dict[str, Any] = {"updated_at": utcnow()}
    if payload.full_name is not None:
        name = " ".join(clean_str(payload.full_name, 80).split())
        if len(name) < 2:
            api_error(422, "VALIDATION_ERROR", "Enter your full name.", {"full_name": "Enter at least 2 characters"})
        update["full_name"] = name
    if payload.discord_username is not None:
        update["discord_username"] = clean_str(payload.discord_username, 80)
    db.users.update_one({"_id": user["_id"]}, {"$set": update})
    db.notifications.update_many(
        {"audience": "user", "user_id": user["_id"]},
        {"$set": {"user_name": update.get("full_name", user.get("full_name", ""))}},
    )
    fresh = db.users.find_one({"_id": user["_id"]})
    return {"message": "Profile updated.", "user": user_public(fresh)}


@router.post("/profile/change-password")
def change_password(payload: ChangePasswordIn, request: Request, response: Response) -> dict[str, Any]:
    user = require_verified(request)
    if not verify_password(payload.current_password, user.get("password_hash", "")):
        api_error(400, "INVALID_PASSWORD", "Your current password is incorrect.", {"current_password": "Incorrect password"})
    validate_password(payload.new_password, "new_password")
    if payload.new_password != payload.confirm_password:
        api_error(422, "PASSWORD_MISMATCH", "Passwords do not match.", {"confirm_password": "Passwords do not match"})
    if payload.current_password == payload.new_password:
        api_error(422, "PASSWORD_REUSE", "Choose a password you haven't used before.", {"new_password": "Choose a new password"})

    now = utcnow()
    db.users.update_one(
        {"_id": user["_id"]}, {"$set": {"password_hash": hash_password(payload.new_password), "updated_at": now}}
    )
    revoke_all_sessions(user["_id"])
    fresh = db.users.find_one({"_id": user["_id"]})
    session = issue_session(fresh, request, response, False)
    send_email(
        fresh["email"],
        "Your FundX Network password was changed",
        "password_changed",
        "Your password was changed",
        "Your password was updated and all other sessions were signed out. If this wasn't you, contact support immediately.",
        user_id=fresh["_id"],
    )
    add_in_app(fresh["_id"], "security", "Password changed", "Your password was updated successfully.", None)
    return {"message": "Password updated successfully.", **session}
