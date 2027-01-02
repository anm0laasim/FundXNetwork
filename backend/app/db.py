import logging
from datetime import timedelta
from typing import Any

from pymongo import ASCENDING, DESCENDING, MongoClient, ReturnDocument
from pymongo.errors import DuplicateKeyError

from .config import settings
from .utils import utcnow

log = logging.getLogger("fundx.db")

_client: MongoClient | None = None


def get_client() -> MongoClient:
    global _client
    if _client is None:
        _client = MongoClient(
            settings.mongodb_uri,
            serverSelectionTimeoutMS=8000,
            tz_aware=True,
        )
    return _client


class _DB:
    def __getattr__(self, name: str):
        return get_client()[settings.mongodb_db_name][name]

    def __getitem__(self, name: str):
        return get_client()[settings.mongodb_db_name][name]


def close_client() -> None:
    global _client
    if _client is not None:
        _client.close()
        _client = None


def clear_database() -> None:
    """Remove all documents. Atlas application users cannot drop databases, so delete per collection."""
    database = get_client()[settings.mongodb_db_name]
    for name in database.list_collection_names():
        database[name].delete_many({})


db = _DB()


def _migrate_realms() -> None:
    """Give every existing account an identity realm before the unique index changes."""
    db.users.update_many(
        {"realm": {"$exists": False}, "role": {"$in": ["admin", "owner"]}},
        {"$set": {"realm": "admin"}},
    )
    db.users.update_many({"realm": {"$exists": False}}, {"$set": {"realm": "client"}})


def ensure_indexes() -> None:
    _migrate_realms()
    # Emails are unique per area, not globally: the owner can use the same email
    # for an Admin Panel account and a separate Client Area account.
    indexes = db.users.index_information()
    for name, spec in indexes.items():
        keys = list(spec.get("key", []))
        if spec.get("unique") and keys == [("email", 1)]:
            db.users.drop_index(name)
    db.users.create_index([("email", ASCENDING), ("realm", ASCENDING)], unique=True, name="uniq_email_realm")
    db.users.create_index([("realm", ASCENDING), ("role", ASCENDING), ("status", ASCENDING)])

    db.refresh_tokens.create_index("token_hash", unique=True)
    db.refresh_tokens.create_index("jti", unique=True)
    db.refresh_tokens.create_index("user_id")
    db.refresh_tokens.create_index([("user_id", ASCENDING), ("session_id", ASCENDING)])
    db.refresh_tokens.create_index("expires_at", expireAfterSeconds=0)

    db.email_tokens.create_index("token_hash", unique=True)
    db.email_tokens.create_index("user_id")
    db.email_tokens.create_index("expires_at", expireAfterSeconds=0)
    db.rate_limits.create_index("expires_at", expireAfterSeconds=0)

    db.two_factor_challenges.create_index("token_hash", unique=True)
    db.two_factor_challenges.create_index("user_id")
    db.two_factor_challenges.create_index("expires_at", expireAfterSeconds=0)

    db.login_history.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])
    db.login_history.create_index("created_at", expireAfterSeconds=90 * 24 * 3600)

    db.packages.create_index("slug", unique=True)

    db.cycles.create_index([("package_id", ASCENDING), ("status", ASCENDING)])
    db.cycles.create_index([("package_id", ASCENDING), ("starts_at", DESCENDING)])

    db.package_interests.create_index(
        [("user_id", ASCENDING), ("package_id", ASCENDING), ("cycle_id", ASCENDING)],
        unique=True,
        partialFilterExpression={"active": True},
        name="uniq_active_interest",
    )
    db.package_interests.create_index([("package_id", ASCENDING), ("cycle_id", ASCENDING), ("active", ASCENDING)])

    db.payments.create_index("reference", unique=True)
    db.payments.create_index([("user_id", ASCENDING), ("status", ASCENDING)])
    db.payments.create_index([("status", ASCENDING), ("created_at", DESCENDING)])
    db.payments.create_index(
        [("user_id", ASCENDING), ("package_id", ASCENDING), ("cycle_id", ASCENDING)],
        unique=True,
        partialFilterExpression={"active": True},
        name="uniq_active_payment",
    )

    db.cycle_participants.create_index(
        [("user_id", ASCENDING), ("package_id", ASCENDING), ("cycle_id", ASCENDING)], unique=True
    )
    db.cycle_participants.create_index([("cycle_id", ASCENDING), ("status", ASCENDING)])
    db.cycle_participants.create_index("user_id")

    db.round_progress.create_index([("user_id", ASCENDING), ("package_id", ASCENDING)], unique=True)
    db.round_progress.create_index("status")

    db.loyalty.create_index("user_id", unique=True)

    db.giveaways.create_index([("status", ASCENDING), ("ends_at", ASCENDING)])
    db.giveaway_participants.create_index([("giveaway_id", ASCENDING), ("user_id", ASCENDING)], unique=True)
    db.giveaway_participants.create_index("user_id")

    db.account_allocations.create_index([("user_id", ASCENDING), ("package_id", ASCENDING)], unique=True)
    db.account_allocations.create_index("status")

    db.notifications.create_index([("audience", ASCENDING), ("created_at", DESCENDING)])
    db.notifications.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])

    db.admin_activity_logs.create_index([("created_at", DESCENDING)])
    db.admin_activity_logs.create_index("admin_id")

    db.faqs.create_index([("order", ASCENDING)])
    db.contact_messages.create_index([("created_at", DESCENDING)])


DEFAULT_FAQS = [
    ("General", "What is FundX Network?", "An affordable trading account opportunity platform with participation packages and giveaway cycles."),
    ("General", "Is FundX Network a prop firm?", "No. FundX Network is not a prop firm and does not provide trading capital itself."),
    ("Packages", "What does each package offer?", "$10, $25 and $50 packages map to $10K, $25K and $50K account opportunities."),
    ("Participation", "Can I enter the same package twice in one cycle?", "No. One entry per user per package per cycle. You can enter all three packages."),
    ("Payments", "When does my entry become confirmed?", "Only after FundX staff manually verify and approve your payment. Submitting proof alone does not activate an entry."),
    ("Giveaway Cycles", "How many winners are selected?", "Three winners per package per cycle, once at least 25 confirmed participants are reached."),
    ("Five-Round Benefit", "How does the five-round benefit work?", "After five eligible unsuccessful rounds without winning, the confirmation benefit applies under the published rules."),
    ("Partner Firms", "Which firms can winners choose from?", "Firms approved by FundX administrators. The list is managed in the admin panel."),
]

DEFAULT_FIRMS = [
    "Funded Trader Markets (FTM)",
    "Blue Guardian",
    "Aqua Funded",
    "Funded Hive",
    "Goat Funded Trader",
]

DEFAULT_ACCOUNT_TYPES = [
    ("Instant Funding", "A funded-style account is offered without a separate evaluation stage."),
    ("1-Step Challenge", "A single evaluation stage must be completed before the account is offered."),
    ("2-Step Challenge", "Two evaluation stages must be completed in sequence."),
]

DEFAULT_PAYMENT_METHODS = [
    ("USDT (ERC20)", "Send USDT on the Ethereum (ERC20) network to the wallet address below, then submit your transaction ID and a screenshot of the transfer.", "0xe12aafd3119172056ece2352709884bf07c784ee", "USDT ERC20"),
    ("USDC (ERC20)", "Send USDC on the Ethereum (ERC20) network to the wallet address below, then submit your transaction ID and a screenshot of the transfer.", "0x2BEfB0eA85cAdFAb471f85c3dC27eb7e8A4688D5", "USDC ERC20"),
    ("MetaMask (USDC)", "Send USDC from MetaMask on the Ethereum network to the wallet address below, then submit your transaction ID and a screenshot of the transfer.", "0x4ae019eec45f8c1f8f306864e8bd4a71eab6ef5e", "USDC ERC20"),
]

DEFAULT_SETTINGS = {
    "site_title": "FundX Network",
    "support_email": "support.fundxnetwork@gmail.com",
    "discord_url": "https://discord.gg/TEY3AAfa",
    "announcement": "Bigger opportunities. Smaller budgets. Explore our $10, $25 and $50 participation packages.",
    "homepage_hero_title": "BIGGER OPPORTUNITIES. SMALLER BUDGETS.",
    "footer_note": "Participation involves risk; nothing here guarantees winnings or trading results.",
    "discord_server": "Not connected",
    "discord_confirmed_channel": "Not set",
    "discord_package_roles": "Not set",
    "support_hours": "Replies within 24 hours",
}


def _seed_content() -> None:
    now = utcnow()
    if db.faqs.count_documents({}) == 0:
        db.faqs.insert_many(
            [
                {"category": c, "question": q, "answer": a, "order": i + 1, "status": "published", "created_at": now, "updated_at": now}
                for i, (c, q, a) in enumerate(DEFAULT_FAQS)
            ]
        )
    if db.partner_firms.count_documents({}) == 0:
        db.partner_firms.insert_many(
            [
                {"name": n, "account_types": [], "sizes": "", "code": "", "logo_url": "", "status": "enabled", "created_at": now, "updated_at": now}
                for n in DEFAULT_FIRMS
            ]
        )
    if db.account_types.count_documents({}) == 0:
        db.account_types.insert_many(
            [
                {"name": n, "description": d, "status": "enabled", "created_at": now, "updated_at": now}
                for n, d in DEFAULT_ACCOUNT_TYPES
            ]
        )
    if db.payment_methods.count_documents({}) == 0:
        db.payment_methods.insert_many(
            [
                {"name": n, "instructions": ins, "wallet_address": w, "network": net, "status": "enabled", "created_at": now, "updated_at": now}
                for n, ins, w, net in DEFAULT_PAYMENT_METHODS
            ]
        )
    for key, value in DEFAULT_SETTINGS.items():
        db.settings.update_one({"_id": key}, {"$setOnInsert": {"value": value, "updated_at": now}}, upsert=True)


def _seed_admin() -> None:
    from .security import hash_password  # local import avoids a circular import

    email = settings.admin_email.lower()
    existing = db.users.find_one({"email": email, "realm": "admin"})
    if existing:
        if existing.get("role") != "owner" or existing.get("realm") != "admin":
            db.users.update_one(
                {"_id": existing["_id"]},
                {"$set": {"role": "owner", "realm": "admin", "updated_at": utcnow()}},
            )
        return
    if not settings.admin_password:
        log.warning("ADMIN_PASSWORD is not set; skipping admin bootstrap.")
        return
    if len(settings.admin_password) < 10:
        log.warning("ADMIN_PASSWORD must be at least 10 characters; skipping admin bootstrap.")
        return
    now = utcnow()
    db.users.insert_one(
        {
            "full_name": settings.admin_name,
            "email": email,
            "password_hash": hash_password(settings.admin_password),
            "discord_username": "",
            "role": "owner",
            "realm": "admin",
            "is_verified": True,
            "verified_at": now,
            "status": "active",
            "created_at": now,
            "updated_at": now,
            "last_login_at": None,
        }
    )
    log.info("Seeded admin account %s", email)


def _seed_packages_and_cycles() -> None:
    now = utcnow()
    specs = [
        ("starter", "Starter", 10, 10, "10,000"),
        ("growth", "Growth", 25, 25, "25,000"),
        ("elite", "Elite", 50, 50, "50,000"),
    ]
    for slug, name, price, price_int, opportunity in specs:
        existing = db.packages.find_one({"slug": slug})
        if not existing:
            pkg = db.packages.insert_one(
                {
                    "slug": slug,
                    "name": name,
                    "price": price_int,
                    "price_cents": price_int * 100,
                    "opportunity_value": int(opportunity.replace(",", "")),
                    "opportunity_label": opportunity,
                    "min_participants": 25,
                    "winners_per_cycle": 3,
                    "description": f"${price} entry package with a chance to win a ${opportunity} funded account opportunity.",
                    "status": "active",
                    "created_at": now,
                    "updated_at": now,
                }
            ).inserted_id
        else:
            pkg = existing["_id"]

        if db.cycles.count_documents({"package_id": pkg}) == 0:
            db.cycles.insert_one(
                {
                    "package_id": pkg,
                    "package_name": name,
                    "name": "Cycle 1",
                    "cycle_number": 1,
                    "starts_at": now,
                    "ends_at": now + timedelta(days=5),
                    "status": "active",
                    "payment_collection_open": False,
                    "min_participants": 25,
                    "winners_per_cycle": 3,
                    "created_by": None,
                    "created_at": now,
                    "updated_at": now,
                    "activated_at": now,
                    "completed_at": None,
                }
            )


def _seed_giveaways() -> None:
    now = utcnow()
    if db.giveaways.count_documents({}) > 0:
        return
    db.giveaways.insert_many(
        [
            {
                "name": "Third-Cycle Loyalty Giveaway",
                "description": "An exclusive giveaway for members who remain active through their third qualifying cycle.",
                "prize_details": "Sponsored funded account opportunity through a supported partner firm.",
                "type": "third_cycle_loyalty",
                "starts_at": now,
                "ends_at": now + timedelta(days=60),
                "status": "active",
                "winners_count": 1,
                "created_by": None,
                "published_at": None,
                "created_at": now,
                "updated_at": now,
            },
            {
                "name": "FundX Community Giveaway",
                "description": "Open to every verified FundX Network member. One entry per member.",
                "prize_details": "Funded account opportunity credit applied to your chosen partner firm.",
                "type": "general",
                "starts_at": now,
                "ends_at": now + timedelta(days=14),
                "status": "active",
                "winners_count": 3,
                "created_by": None,
                "published_at": None,
                "created_at": now,
                "updated_at": now,
            },
        ]
    )


BOOTSTRAP_VERSION = "4"


def bootstrap() -> None:
    """Create indexes and seed once per database; later cold starts skip the work."""
    marker = db.meta.find_one({"_id": "bootstrap"})
    if marker and marker.get("version") == BOOTSTRAP_VERSION:
        return
    ensure_indexes()
    if settings.seed_data:
        _seed_content()
        _seed_packages_and_cycles()
        _seed_giveaways()
    _seed_admin()
    db.meta.update_one(
        {"_id": "bootstrap"},
        {"$set": {"version": BOOTSTRAP_VERSION, "bootstrapped_at": utcnow()}},
        upsert=True,
    )


def next_sequence(name: str) -> int:
    doc = db.counters.find_one_and_update(
        {"_id": name}, {"$inc": {"value": 1}}, upsert=True, return_document=ReturnDocument.AFTER
    )
    return int(doc["value"])


def get_current_cycle(package_id) -> dict[str, Any] | None:
    """Return the cycle that interest and payments currently belong to."""
    active = db.cycles.find_one({"package_id": package_id, "status": "active"}, sort=[("starts_at", DESCENDING)])
    if active:
        return active
    return db.cycles.find_one({"package_id": package_id, "status": "upcoming"}, sort=[("starts_at", ASCENDING)])


def is_duplicate_key(exc: Exception) -> bool:
    return isinstance(exc, DuplicateKeyError)
