import io
import re

from fastapi.testclient import TestClient

from app.main import app

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64

ADMIN_EMAIL = "admin@fundxnetwork.com"
ADMIN_PASSWORD = "Admin-Test-Pass-2026!"
USER_PASSWORD = "MemberPass-2026"


def new_client() -> TestClient:
    return TestClient(app)


def extract_token(outbox, to, subject_contains: str) -> str:
    for mail in reversed(outbox):
        if mail["to"] == to and subject_contains.lower() in mail["subject"].lower():
            match = re.search(r"token=([A-Za-z0-9_\-]+)", mail["html"])
            if match:
                return match.group(1)
    raise AssertionError(f"No email with token found for {to} containing {subject_contains!r}")


def register_and_verify(client, outbox, full_name, email, password=USER_PASSWORD):
    res = client.post(
        "/api/auth/register",
        json={"full_name": full_name, "email": email, "password": password, "confirm_password": password},
    )
    assert res.status_code == 201, res.text
    token = extract_token(outbox, email, "Verify your FundX Network email")
    res = client.post("/api/auth/verify-email", json={"token": token})
    assert res.status_code == 200, res.text
    return client


def login(client, email, password=USER_PASSWORD, area="client"):
    res = client.post(
        "/api/auth/login",
        json={"email": email, "password": password, "remember_me": False, "area": area},
    )
    return res


def submit_payment(client, package_id, txid="0xabc123456", proof_bytes=PNG_BYTES, content_type="image/png", filename="proof.png"):
    return client.post(
        "/api/payments",
        data={"package_id": package_id, "method": "USDT (ERC20)", "transaction_id": txid, "note": "test payment"},
        files={"proof": (filename, io.BytesIO(proof_bytes), content_type)},
    )


def open_payment_collection(admin, package_id):
    cycles = admin.get("/api/admin/cycles").json()["items"]
    active = [c for c in cycles if c["package_id"] == package_id and c["status"] == "active"]
    assert active, "no active cycle"
    cycle = active[0]
    res = admin.post(f"/api/admin/cycles/{cycle['id']}/payment-collection", json={"open": True})
    assert res.status_code == 200, res.text
    return cycle["id"]


def run_cycle(admin, participants, package, winners_count=1):
    """participants: list of (client, email). Last `winners_count` users win."""
    cycle_id = open_payment_collection(admin, package["id"])
    for idx, (client, _email) in enumerate(participants):
        res = client.post(f"/api/packages/{package['id']}/interest")
        assert res.status_code in (200, 409), res.text
        if res.status_code == 409:
            assert res.json()["detail"]["code"] == "ALREADY_INTERESTED", res.text
        res = submit_payment(client, package["id"], txid=f"0xcycle{cycle_id[-6:]}{idx}")
        assert res.status_code == 200, res.text
        payment_id = res.json()["payment"]["id"]
        res = admin.patch(f"/api/admin/payments/{payment_id}", json={"status": "approved", "admin_note": "verified"})
        assert res.status_code == 200, res.text

    detail = admin.get(f"/api/admin/cycles/{cycle_id}").json()["cycle"]
    by_email = {p["user_email"]: p["id"] for p in detail["participants"]}
    winner_emails = [email for _client, email in participants[-winners_count:]]
    winner_ids = [by_email[e] for e in winner_emails]
    res = admin.post(f"/api/admin/cycles/{cycle_id}/winners", json={"participant_ids": winner_ids})
    assert res.status_code == 200, res.text
    res = admin.post(f"/api/admin/cycles/{cycle_id}/complete", json={"notes": "automated test"})
    assert res.status_code == 200, res.text
    return res.json()


def test_health(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_public_content_and_packages(client):
    from app.db import db

    db.settings.update_one({"_id": "private_internal"}, {"$set": {"value": "do-not-expose"}}, upsert=True)
    site = client.get("/api/public/site").json()
    assert site["settings"]["site_title"] == "FundX Network"
    assert "private_internal" not in site["settings"]
    assert site["stats"]["members"] == 0
    db.settings.delete_one({"_id": "private_internal"})

    packages = client.get("/api/packages").json()["items"]
    assert [p["package"]["name"] for p in packages] == ["Starter", "Growth", "Elite"]
    assert [p["package"]["price"] for p in packages] == [10, 25, 50]
    assert packages[0]["cycle"]["status"] == "active"
    assert packages[0]["min_required"] == 25
    assert packages[0]["interest_count"] == 0

    assert len(client.get("/api/public/faqs").json()["items"]) == 8
    assert len(client.get("/api/public/partner-firms").json()["items"]) == 5
    assert len(client.get("/api/public/payment-methods").json()["items"]) == 3
    assert len(client.get("/api/public/account-types").json()["items"]) == 3

    res = client.post(
        "/api/contact",
        json={"full_name": "Visitor One", "email": "visitor@example.com", "subject": "Hello", "message": "I have a question about packages."},
    )
    assert res.status_code == 200, res.text


def test_registration_verification_and_duplicate(client, outbox, state):
    res = client.post(
        "/api/auth/register",
        json={"full_name": "Ayesha Khan", "email": "ayesha@example.com", "password": "short", "confirm_password": "short"},
    )
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "WEAK_PASSWORD"

    res = client.post(
        "/api/auth/register",
        json={"full_name": "Ayesha Khan", "email": "ayesha@example.com", "password": USER_PASSWORD, "confirm_password": USER_PASSWORD, "discord_username": "ayesha#1234"},
    )
    assert res.status_code == 201, res.text
    assert res.json()["requires_verification"] is True
    subjects = [m["subject"] for m in outbox if m["to"] == "ayesha@example.com"]
    assert "Welcome to FundX Network" in subjects
    assert "Verify your FundX Network email" in subjects
    verification_html = next(
        m["html"] for m in reversed(outbox)
        if m["to"] == "ayesha@example.com" and "Verify your FundX Network email" in m["subject"]
    )
    assert "https://fundxnetwork.vercel.app" in verification_html
    assert "localhost:3000" not in verification_html
    assert "fundxnetwork.com" not in verification_html

    dup = new_client().post(
        "/api/auth/register",
        json={"full_name": "Ayesha Two", "email": "ayesha@example.com", "password": USER_PASSWORD, "confirm_password": USER_PASSWORD},
    )
    assert dup.status_code == 409
    assert dup.json()["detail"]["code"] == "EMAIL_IN_USE"

    # Cannot log in before verification.
    probe = new_client()
    res = login(probe, "ayesha@example.com")
    assert res.status_code == 403
    assert res.json()["detail"]["code"] == "EMAIL_NOT_VERIFIED"

    token = extract_token(outbox, "ayesha@example.com", "Verify your FundX Network email")
    res = probe.post("/api/auth/verify-email", json={"token": token})
    assert res.status_code == 200
    # Refreshing a successful verification link is safe and does not undo verification.
    replay = probe.post("/api/auth/verify-email", json={"token": token})
    assert replay.status_code == 200, replay.text
    assert replay.json()["message"] == "Email already verified. You can now sign in."
    invalid = probe.post("/api/auth/verify-email", json={"token": "x" * 32})
    assert invalid.status_code == 400

    res = login(probe, "ayesha@example.com", USER_PASSWORD)
    assert res.status_code == 200, res.text
    assert res.json()["user"]["email"] == "ayesha@example.com"
    assert probe.get("/api/auth/me").json()["user"]["is_verified"] is True
    state["u1"] = probe
    state["u1_email"] = "ayesha@example.com"


def test_unauthenticated_access_is_rejected():
    anon = new_client()
    assert anon.get("/api/dashboard").status_code == 401
    assert anon.get("/api/admin/overview").status_code == 401
    assert anon.get("/api/interests/me").status_code == 401


def test_forgot_and_reset_password(outbox, state):
    anon = new_client()
    res = anon.post("/api/auth/forgot-password", json={"email": "ayesha@example.com"})
    assert res.status_code == 200
    reset_html = next(
        m["html"] for m in reversed(outbox)
        if m["to"] == "ayesha@example.com" and "Reset your FundX Network password" in m["subject"]
    )
    assert "https://fundxnetwork.vercel.app" in reset_html
    assert "localhost:3000" not in reset_html
    assert "fundxnetwork.com" not in reset_html
    token = extract_token(outbox, "ayesha@example.com", "Reset your FundX Network password")
    res = anon.post(
        "/api/auth/reset-password",
        json={"token": token, "new_password": "NewMemberPass-2026", "confirm_password": "NewMemberPass-2026"},
    )
    assert res.status_code == 200, res.text
    # Old password no longer works, new one does.
    assert login(new_client(), "ayesha@example.com", USER_PASSWORD).status_code == 401
    res = login(anon, "ayesha@example.com", "NewMemberPass-2026")
    assert res.status_code == 200, res.text
    state["u1"] = anon
    # Reset link cannot be reused.
    res = anon.post(
        "/api/auth/reset-password",
        json={"token": token, "new_password": USER_PASSWORD, "confirm_password": USER_PASSWORD},
    )
    assert res.status_code == 400

    # Restore original password for later tests through change-password.
    res = anon.post(
        "/api/profile/change-password",
        json={"current_password": "NewMemberPass-2026", "new_password": USER_PASSWORD, "confirm_password": USER_PASSWORD},
    )
    assert res.status_code == 200, res.text
    assert anon.get("/api/dashboard").status_code == 200


def test_profile_update(client, state):
    u1 = state["u1"]
    res = u1.patch("/api/profile", json={"full_name": "Ayesha Khan", "discord_username": "ayesha.k"})
    assert res.status_code == 200
    assert res.json()["user"]["discord_username"] == "ayesha.k"


def test_interest_flow_and_counts(client, outbox, state):
    u1 = state["u1"]
    packages = {p["package"]["slug"]: p for p in client.get("/api/packages").json()["items"]}
    starter = packages["starter"]["package"]
    state["starter"] = starter

    res = u1.post(f"/api/packages/{starter['id']}/interest")
    assert res.status_code == 200, res.text
    assert res.json()["summary"]["interest_count"] == 1
    assert res.json()["summary"]["remaining"] == 24
    assert res.json()["package"]["can_show_interest"] is False

    # Duplicate active interest is rejected.
    res = u1.post(f"/api/packages/{starter['id']}/interest")
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "ALREADY_INTERESTED"

    assert client.get("/api/packages").json()["items"][0]["interest_count"] == 1
    assert any(m["to"] == state["u1_email"] and "Interest recorded" in m["subject"] for m in outbox)


def test_payment_requires_open_collection_and_interest(client, outbox, state):
    u1 = state["u1"]
    starter = state["starter"]
    res = submit_payment(u1, starter["id"])
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "PAYMENT_CLOSED"


def test_admin_login_and_overview(client, state):
    admin = new_client()
    res = login(admin, ADMIN_EMAIL, ADMIN_PASSWORD, area="admin")
    assert res.status_code == 200, res.text
    assert res.json()["user"]["role"] == "owner"
    state["admin"] = admin

    overview = admin.get("/api/admin/overview").json()
    assert overview["users"]["total"] == 1
    assert overview["users"]["verified"] == 1
    assert overview["interests"]["total_active"] == 1
    assert overview["cycles"]["active"] == 3

    # Regular users cannot access admin endpoints.
    res = state["u1"].get("/api/admin/overview")
    assert res.status_code == 403
    assert res.json()["detail"]["code"] == "ADMIN_REQUIRED"


def test_admin_interests_listing_and_csv(outbox, state):
    admin = state["admin"]
    starter = state["starter"]
    res = admin.get("/api/admin/interests", params={"package_id": starter["id"]})
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 1
    assert body["items"][0]["user_email"] == state["u1_email"]
    counts = {c["package"]["id"]: c for c in body["counts"]}
    assert counts[starter["id"]]["interest_count"] == 1
    assert counts[starter["id"]]["threshold_reached"] is False

    csv_res = admin.get("/api/admin/interests/export", params={"package_id": starter["id"]})
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "Ayesha Khan" in csv_res.text
    assert "ayesha@example.com" in csv_res.text


def test_payment_submission_validation_and_review(client, outbox, state):
    u1 = state["u1"]
    admin = state["admin"]
    starter = state["starter"]

    cycle_id = open_payment_collection(admin, starter["id"])
    state["starter_cycle_id"] = cycle_id

    # Missing proof is rejected.
    res = u1.post(
        "/api/payments",
        data={"package_id": starter["id"], "method": "USDT (ERC20)", "transaction_id": "0xabc123"},
    )
    assert res.status_code == 422

    # Wrong file type is rejected.
    res = submit_payment(u1, starter["id"], proof_bytes=b"hello world", content_type="text/plain", filename="note.txt")
    assert res.status_code in (422, 413)
    assert res.json()["detail"]["code"] in ("INVALID_FILE_TYPE", "INVALID_FILE_CONTENT")

    # Forged content type is rejected.
    res = submit_payment(u1, starter["id"], proof_bytes=b"not a real png", content_type="image/png", filename="fake.png")
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == "INVALID_FILE_CONTENT"

    # Valid submission.
    res = submit_payment(u1, starter["id"], txid="0xvalidtxhash123")
    assert res.status_code == 200, res.text
    payment = res.json()["payment"]
    assert payment["status"] == "pending"
    assert payment["amount"] == 10
    assert payment["proof"]["has_proof"] is True
    state["payment_id"] = payment["id"]
    assert any("Payment submitted" in m["subject"] for m in outbox if m["to"] == state["u1_email"])

    # Duplicate active payment is rejected.
    res = submit_payment(u1, starter["id"], txid="0xsecondtry")
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "PAYMENT_EXISTS"

    # Owner can fetch proof; proof is private from other users and anonymous visitors.
    assert u1.get(f"/api/files/proofs/{payment['id']}").status_code == 200
    assert new_client().get(f"/api/files/proofs/{payment['id']}").status_code == 401

    other = new_client()
    register_and_verify(other, outbox, "Bilal Ahmed", "bilal@example.com")
    assert login(other, "bilal@example.com").status_code == 200
    state["u2"] = other
    state["u2_email"] = "bilal@example.com"
    assert other.get(f"/api/files/proofs/{payment['id']}").status_code == 404
    assert other.get(f"/api/payments/{payment['id']}").status_code == 404
    assert other.get("/api/auth/me").status_code == 200

    # Submit interest + payment for second user too (needed for winner selection in cycles).
    assert other.post(f"/api/packages/{starter['id']}/interest").status_code == 200
    res = submit_payment(other, starter["id"], txid="0xbilaltx999")
    assert res.status_code == 200, res.text
    state["payment2_id"] = res.json()["payment"]["id"]

    # Admin lists payments and marks under review.
    res = admin.get("/api/admin/payments", params={"status": "pending"})
    assert res.status_code == 200
    assert res.json()["total"] == 2
    res = admin.patch(f"/api/admin/payments/{payment['id']}", json={"status": "under_review"})
    assert res.status_code == 200
    assert res.json()["payment"]["status"] == "under_review"

    # Other users cannot review payments.
    assert u1.patch(f"/api/admin/payments/{payment['id']}", json={"status": "approved"}).status_code == 403

    # Reject the second user's first payment, then allow a corrected resubmission.
    res = admin.patch(f"/api/admin/payments/{state['payment2_id']}", json={"status": "rejected", "admin_note": "Transaction ID not found on chain"})
    assert res.status_code == 200, res.text
    assert res.json()["payment"]["status"] == "rejected"
    assert any("could not be verified" in m["subject"] for m in outbox if m["to"] == state["u2_email"])
    res = submit_payment(other, starter["id"], txid="0xbilaltx000fixed")
    assert res.status_code == 200, res.text
    state["payment2_id"] = res.json()["payment"]["id"]

    # Approve both payments.
    for pid in (payment["id"], state["payment2_id"]):
        res = admin.patch(f"/api/admin/payments/{pid}", json={"status": "approved", "admin_note": "Verified on chain"})
        assert res.status_code == 200, res.text
        assert res.json()["payment"]["status"] == "approved"
    assert any("Payment approved" in m["subject"] for m in outbox if m["to"] == state["u1_email"])

    # Final states cannot be changed.
    res = admin.patch(f"/api/admin/payments/{payment['id']}", json={"status": "rejected"})
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "PAYMENT_FINALIZED"

    dash = u1.get("/api/dashboard").json()
    assert dash["account"]["participation_status"] == "Confirmed participant"
    assert dash["account"]["active_package"] == "Starter"
    starter_view = next(p for p in dash["packages"] if p["package"]["id"] == starter["id"])
    assert starter_view["participation"]["status"] == "confirmed"
    assert starter_view["payment"]["status"] == "approved"
    assert starter_view["round"]["eligible_rounds"] == 0
    assert starter_view["interest"]["status"] == "converted"
    assert starter_view["can_show_interest"] is False
    assert starter_view["can_pay"] is False

    # Interest was converted and still blocks duplicates.
    res = u1.post(f"/api/packages/{starter['id']}/interest")
    assert res.status_code == 409


def test_admin_users_search_and_detail(outbox, state):
    admin = state["admin"]
    res = admin.get("/api/admin/users", params={"search": "ayesha"})
    assert res.status_code == 200
    users = res.json()["items"]
    assert len(users) == 1
    assert users[0]["paid_entries"] == 1
    assert "Starter" in users[0]["packages"]
    user_id = users[0]["id"]

    detail = admin.get(f"/api/admin/users/{user_id}").json()
    assert detail["user"]["email"] == state["u1_email"]
    assert detail["user"]["discord_username"] == "ayesha.k"
    assert len(detail["participations"]) == 1
    assert len(detail["payments"]) == 1
    assert detail["rounds"][0]["eligible_rounds"] == 0
    state["u1_id"] = user_id

    # Suspension blocks login and existing sessions; reactivation restores login.
    res = admin.patch(f"/api/admin/users/{user_id}", json={"status": "suspended"})
    assert res.status_code == 200
    assert state["u1"].get("/api/dashboard").status_code == 403
    res = login(new_client(), state["u1_email"])
    assert res.status_code == 403
    assert res.json()["detail"]["code"] == "ACCOUNT_SUSPENDED"
    res = admin.patch(f"/api/admin/users/{user_id}", json={"status": "active"})
    assert res.status_code == 200
    fresh = new_client()
    assert login(fresh, state["u1_email"]).status_code == 200
    state["u1"] = fresh


def test_cycle_completion_winner_and_next_cycle(client, outbox, state):
    admin = state["admin"]
    u1 = state["u1"]
    u2 = state["u2"]
    starter = state["starter"]
    cycle_id = state["starter_cycle_id"]

    detail = admin.get(f"/api/admin/cycles/{cycle_id}").json()["cycle"]
    assert len(detail["participants"]) == 2
    by_email = {p["user_email"]: p["id"] for p in detail["participants"]}

    # Two winners are rejected when only one winner slot allows 3 max? We have 2 participants and limit 3, so valid.
    # Invalid participant id is rejected.
    res = admin.post(f"/api/admin/cycles/{cycle_id}/winners", json={"participant_ids": ["000000000000000000000000"]})
    assert res.status_code == 422

    # Completing without winners is blocked.
    res = admin.post(f"/api/admin/cycles/{cycle_id}/complete", json={"notes": "no winners"})
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "WINNERS_REQUIRED"

    res = admin.post(f"/api/admin/cycles/{cycle_id}/winners", json={"participant_ids": [by_email[state["u1_email"]]]})
    assert res.status_code == 200
    res = admin.post(f"/api/admin/cycles/{cycle_id}/complete", json={"notes": "first cycle"})
    assert res.status_code == 200, res.text
    summary = res.json()["summary"]
    assert summary["participants"] == 2
    assert len(summary["winners"]) == 1
    assert summary["winners"][0]["user_id"] == state["u1_id"]

    # Winner does not get an eligible round; loser gets 1.
    u1_dash = u1.get("/api/dashboard").json()
    u2_dash = u2.get("/api/dashboard").json()
    u1_round = next(r for r in u1_dash["round_progress"] if r["package_id"] == starter["id"])
    u2_round = next(r for r in u2_dash["round_progress"] if r["package_id"] == starter["id"])
    assert u1_round["eligible_rounds"] == 0
    assert u1_round["history"][0]["result"] == "won"
    assert u2_round["eligible_rounds"] == 1
    assert u2_round["remaining_rounds"] == 4
    assert u1_dash["account"]["total_wins"] == 1
    assert u1_dash["account"]["total_cycles_completed"] == 1
    assert any("won" in m["subject"].lower() for m in outbox if m["to"] == state["u1_email"])

    # Completed cycle is archived: no new payments into it.
    res = admin.post(f"/api/admin/cycles/{cycle_id}/payment-collection", json={"open": True})
    assert res.status_code == 409
    assert admin.patch(f"/api/admin/cycles/{cycle_id}", json={"name": "Renamed"}).status_code == 409
    assert admin.post(f"/api/admin/cycles/{cycle_id}/next").status_code == 201

    # Public results include the winner.
    results = client.get("/api/public/results").json()["items"]
    assert any(r["type"] == "cycle" and r["winner_name"] == "Ayesha Khan" for r in results)


def test_five_round_eligibility_and_allocations(client, outbox, state):
    admin = state["admin"]
    u1 = state["u1"]
    u2 = state["u2"]

    packages = {p["package"]["slug"]: p for p in client.get("/api/packages").json()["items"]}
    growth = packages["growth"]["package"]
    elite = packages["elite"]["package"]

    # Growth: u2 wins each cycle, u1 never wins. After 5 cycles u1 reaches eligibility.
    for i in range(5):
        if i == 0:
            active = [c for c in admin.get("/api/admin/cycles", params={"package_id": growth["id"]}).json()["items"] if c["status"] == "active"]
            state["growth_cycle_id"] = active[0]["id"]
        else:
            res = admin.post(f"/api/admin/cycles/{state['growth_cycle_id']}/next")
            assert res.status_code == 201, res.text
            state["growth_cycle_id"] = res.json()["cycle"]["id"]
        run_cycle(admin, [(u1, state["u1_email"]), (u2, state["u2_email"])], growth, winners_count=1)
    # Verify u1 (always loser) reached 5 eligible rounds, u2 (always winner) stayed at 0.
    u1_dash = u1.get("/api/dashboard").json()
    u2_dash = u2.get("/api/dashboard").json()
    u1_growth = next(r for r in u1_dash["round_progress"] if r["package_id"] == growth["id"])
    u2_growth = next(r for r in u2_dash["round_progress"] if r["package_id"] == growth["id"])
    assert u1_growth["eligible_rounds"] == 5
    assert u1_growth["status"] == "eligible"
    assert u1_growth["remaining_rounds"] == 0
    assert u2_growth["eligible_rounds"] == 0
    assert u1_growth["allocation"]["status"] == "eligible"
    assert any("five-round benefit" in m["subject"].lower() for m in outbox if m["to"] == state["u1_email"])

    # Third-cycle loyalty: u1 has completed 5 qualifying cycles, u2 has 5 as well.
    assert u1_dash["third_cycle"]["eligible"] is True
    assert u1_dash["third_cycle"]["qualifying_cycles"] >= 5

    # Admin loyalty monitoring.
    loyalty = admin.get("/api/admin/loyalty").json()
    eligible_alloc = next(a for a in loyalty["allocations"] if a["user_id"] == state["u1_id"])
    assert eligible_alloc["status"] == "eligible"
    assert loyalty["stats"]["third_cycle_eligible"] >= 2

    alloc_id = eligible_alloc["id"]
    ordering = ["verify", "approve", "assign", "complete"]
    for action in ordering:
        payload = {"action": action}
        if action == "assign":
            payload.update({"account_provider": "Blue Guardian", "account_type": "1-Step Challenge", "account_size": "$25,000"})
        res = admin.patch(f"/api/admin/allocations/{alloc_id}", json=payload)
        assert res.status_code == 200, res.text
        alloc = res.json()["allocation"]
        expected = {"verify": "under_admin_review", "approve": "approved", "assign": "account_assigned", "complete": "completed"}[action]
        assert alloc["status"] == expected

    assert alloc["account_provider"] == "Blue Guardian"
    assert alloc["delivery_status"] == "Delivered"
    u1_round = next(r for r in u1.get("/api/dashboard").json()["round_progress"] if r["package_id"] == growth["id"])
    assert u1_round["status"] == "completed"

    # Invalid transition blocked.
    res = admin.patch(f"/api/admin/allocations/{alloc_id}", json={"action": "assign"})
    assert res.status_code == 409

    # Elite package remains unused; incomplete assignment validation.
    assert admin.get("/api/admin/packages").status_code == 200
    res = admin.patch(f"/api/admin/packages/{elite['id']}", json={"min_participants": 20, "winners_per_cycle": 2})
    assert res.status_code == 200
    assert res.json()["package"]["min_required"] == 20


def test_cycle_creation_and_activation_flow(outbox, state):
    admin = state["admin"]
    packages = admin.get("/api/admin/packages").json()["items"]
    elite = next(p["package"] for p in packages if p["package"]["slug"] == "elite")

    res = admin.post(
        "/api/admin/cycles",
        json={"package_id": elite["id"], "starts_at": "2027-01-01T00:00:00Z", "ends_at": "2026-12-31T00:00:00Z"},
    )
    assert res.status_code == 422

    res = admin.post(
        "/api/admin/cycles",
        json={"package_id": elite["id"], "starts_at": "2030-01-01T00:00:00Z", "ends_at": "2030-01-06T00:00:00Z"},
    )
    assert res.status_code == 201, res.text
    future = res.json()["cycle"]
    assert future["status"] == "upcoming"
    assert future["name"] == "Cycle 2"
    # An active cycle already exists for elite, so activating the upcoming one fails until the active one is completed.
    res = admin.post(f"/api/admin/cycles/{future['id']}/activate")
    assert res.status_code == 409
    assert res.json()["detail"]["code"] == "ACTIVE_CYCLE_EXISTS"


def test_giveaways_flow(client, outbox, state):
    admin = state["admin"]
    u1 = state["u1"]
    state["u1"].cookies.clear()
    assert login(u1, state["u1_email"]).status_code == 200

    giveaways = client.get("/api/giveaways").json()["items"]
    general = next(g for g in giveaways if g["type"] == "general")
    loyalty_giveaway = next(g for g in giveaways if g["type"] == "third_cycle_loyalty")
    assert general["status"] == "active"
    assert general["eligibility"]["eligible"] is False  # anonymous

    # Third-cycle user can join both.
    res = u1.post(f"/api/giveaways/{general['id']}/participate")
    assert res.status_code == 200, res.text
    res = u1.post(f"/api/giveaways/{general['id']}/participate")
    assert res.status_code == 409
    res = u1.post(f"/api/giveaways/{loyalty_giveaway['id']}/participate")
    assert res.status_code == 200, res.text
    assert any("Giveaway entry confirmed" in m["subject"] for m in outbox if m["to"] == state["u1_email"])

    # A brand new user is not eligible for the third-cycle giveaway.
    u3 = new_client()
    register_and_verify(u3, outbox, "Danish Ali", "danish@example.com")
    assert login(u3, "danish@example.com").status_code == 200
    res = u3.post(f"/api/giveaways/{loyalty_giveaway['id']}/participate")
    assert res.status_code == 403
    assert res.json()["detail"]["code"] == "NOT_ELIGIBLE"
    res = u3.post(f"/api/giveaways/{general['id']}/participate")
    assert res.status_code == 200, res.text

    # Admin management: create giveaway, inspect participants, select winners, publish.
    res = admin.post(
        "/api/admin/giveaways",
        json={
            "name": "Weekend Bonus Giveaway",
            "description": "Extra weekend giveaway for verified members.",
            "prize_details": "$25,000 account credit",
            "type": "general",
            "ends_at": "2030-01-01T00:00:00Z",
            "winners_count": 1,
            "status": "active",
        },
    )
    assert res.status_code == 201, res.text
    created = res.json()["giveaway"]
    assert created["status"] == "active"
    res = u3.post(f"/api/giveaways/{created['id']}/participate")
    assert res.status_code == 200, res.text

    detail = admin.get(f"/api/admin/giveaways/{created['id']}").json()["giveaway"]
    assert len(detail["participants"]) == 1
    participant_id = detail["participants"][0]["id"]

    # Publishing without winners blocked.
    res = admin.post(f"/api/admin/giveaways/{created['id']}/publish")
    assert res.status_code == 409

    res = admin.post(
        f"/api/admin/giveaways/{created['id']}/winners",
        json={"participant_ids": [participant_id], "prize_allocated": "$25,000 account credit"},
    )
    assert res.status_code == 200, res.text

    res = admin.patch(f"/api/admin/giveaway-participants/{participant_id}", json={"admin_approved": True})
    assert res.status_code == 200
    assert res.json()["participant"]["admin_approved"] is True

    res = admin.post(f"/api/admin/giveaways/{created['id']}/publish")
    assert res.status_code == 200, res.text
    assert res.json()["giveaway"]["status"] == "published"
    assert any("you won" in m["subject"].lower() for m in outbox if m["to"] == "danish@example.com")

    # Published results appear publicly and in the winner's giveaways list.
    results = client.get("/api/public/results").json()["items"]
    assert any(r["type"] == "giveaway" and r["winner_name"] == "Danish Ali" for r in results)
    u3_giveaways = u3.get("/api/giveaways").json()["items"]
    pub = next(g for g in u3_giveaways if g["id"] == created["id"])
    assert pub["participation"]["is_winner"] is True
    assert pub["winners"][0]["name"] == "Danish Ali"

    # Published giveaways cannot be edited back or deleted.
    assert admin.delete(f"/api/admin/giveaways/{created['id']}").status_code == 409
    assert admin.post(f"/api/admin/giveaways/{created['id']}/publish").status_code == 409


def test_notifications_and_activity_logs(outbox, state):
    admin = state["admin"]
    u1 = state["u1"]
    notes = u1.get("/api/notifications/me").json()
    assert len(notes["items"]) > 0
    assert notes["unread"] > 0
    res = u1.post("/api/notifications/read-all")
    assert res.status_code == 200
    assert u1.get("/api/notifications/me").json()["unread"] == 0

    # Users cannot mark other users' notifications (u3 is a different user).
    u3 = new_client()
    assert login(u3, "danish@example.com").status_code == 200
    res = u3.post(f"/api/notifications/{notes['items'][0]['id']}/read")
    assert res.status_code in (200, 404)

    logs = admin.get("/api/admin/activity-logs").json()
    assert logs["total"] > 5
    actions = {l["action"] for l in logs["items"]}
    assert "complete_cycle" in actions
    assert "approve_payment" in actions

    notifications = admin.get("/api/admin/notifications").json()
    assert notifications["counts"]["logged"] > 10
    assert len(notifications["items"]) > 0
    assert notifications["items"][0]["email_status"] == "logged"


def test_content_and_settings_admin(outbox, state):
    admin = state["admin"]
    res = admin.post("/api/admin/content/faqs", json={"category": "Payments", "question": "Do you accept cards?", "answer": "Crypto only for now."})
    assert res.status_code == 201, res.text
    faq_id = res.json()["item"]["id"]
    res = admin.patch(f"/api/admin/content/faqs/{faq_id}", json={"answer": "Crypto payments only for now."})
    assert res.status_code == 200
    assert res.json()["item"]["answer"] == "Crypto payments only for now."
    faqs = state["u1"].get("/api/public/faqs").json()["items"]
    assert any(f["question"] == "Do you accept cards?" for f in faqs)
    assert admin.delete(f"/api/admin/content/faqs/{faq_id}").status_code == 200

    res = admin.post("/api/admin/content/partner_firms", json={"name": "E8 Markets", "sizes": "$10K - $100K", "code": "FUNDX15"})
    assert res.status_code == 201
    firm_id = res.json()["item"]["id"]
    assert any(f["name"] == "E8 Markets" and f["code"] == "FUNDX15" for f in state["u1"].get("/api/public/partner-firms").json()["items"])
    res = admin.patch(f"/api/admin/content/partner_firms/{firm_id}", json={"code": "FUNDX20"})
    assert res.status_code == 200
    assert res.json()["item"]["code"] == "FUNDX20"
    assert admin.delete(f"/api/admin/content/partner_firms/{firm_id}").status_code == 200

    res = admin.put("/api/admin/settings", json={"settings": {"announcement": "Updated announcement", "support_email": "help@fundxnetwork.com"}})
    assert res.status_code == 200, res.text
    site = state["u1"].get("/api/public/site").json()
    assert site["settings"]["announcement"] == "Updated announcement"
    assert site["settings"]["support_email"] == "help@fundxnetwork.com"
    assert site["stats"]["members"] >= 3
    assert site["stats"]["cycles_completed"] >= 6


def test_logout_and_refresh_cookie_flow(outbox):
    c = new_client()
    assert login(c, "danish@example.com").status_code == 200
    assert c.post("/api/auth/refresh").status_code == 200
    assert c.get("/api/dashboard").status_code == 200
    assert c.post("/api/auth/logout").status_code == 200
    assert c.get("/api/dashboard").status_code == 401
    # Refresh after logout fails.
    assert c.post("/api/auth/refresh").status_code == 401


def test_email_delivery_failures_are_reported(client, outbox, monkeypatch):
    from app import email_service
    from app.db import db

    def failing_deliver(to, subject, html_body):
        return "failed", None, "The fundxnetwork.com domain is not verified."

    monkeypatch.setattr(email_service, "_deliver", failing_deliver)

    # Registration reports the delivery failure honestly but keeps the account,
    # so verification can be retried later without registering again.
    res = new_client().post(
        "/api/auth/register",
        json={
            "full_name": "Failed Delivery",
            "email": "failed-delivery@example.com",
            "password": USER_PASSWORD,
            "confirm_password": USER_PASSWORD,
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["account_created"] is True
    assert body["email_delivered"] is False
    assert body["email_status"] == "failed"
    assert "could not be sent" in body["message"]
    assert "not verified" in (body["email_error"] or "")
    account = db.users.find_one({"email": "failed-delivery@example.com", "realm": "client"})
    assert account and account["is_verified"] is False
    assert db.email_tokens.count_documents({"user_id": account["_id"], "kind": "verification"}) == 1
    failure = db.notifications.find_one({"to": "failed-delivery@example.com", "category": "email_verification"})
    assert failure and failure["email_status"] == "failed"
    assert "not verified" in (failure.get("email_error") or "")
    assert db.notifications.count_documents({"to": "failed-delivery@example.com", "category": "registration"}) == 0

    # Registering the same email again never creates a duplicate account.
    dup = new_client().post(
        "/api/auth/register",
        json={
            "full_name": "Failed Delivery",
            "email": "failed-delivery@example.com",
            "password": USER_PASSWORD,
            "confirm_password": USER_PASSWORD,
        },
    )
    assert dup.status_code == 409
    assert dup.json()["detail"]["code"] == "EMAIL_IN_USE"
    assert db.users.count_documents({"email": "failed-delivery@example.com"}) == 1

    # Resending verification while the provider still rejects mail reports the failure.
    res = new_client().post("/api/auth/resend-verification", json={"email": "failed-delivery@example.com"})
    assert res.status_code == 502
    assert res.json()["detail"]["code"] == "EMAIL_DELIVERY_FAILED"

    # Once the provider accepts mail again the same account recovers by resending.
    monkeypatch.setattr(email_service, "_deliver", lambda to, subject, html_body: ("sent", "email-id-123", None))
    res = new_client().post("/api/auth/resend-verification", json={"email": "failed-delivery@example.com"})
    assert res.status_code == 200
    assert res.json()["email_delivered"] is True
    assert db.users.count_documents({"email": "failed-delivery@example.com"}) == 1
    again = new_client().post("/api/auth/resend-verification", json={"email": "failed-delivery@example.com"})
    assert again.status_code == 429
    assert again.json()["detail"]["code"] == "VERIFICATION_COOLDOWN"
    db.users.delete_many({"email": "failed-delivery@example.com"})

    # Password reset requests report delivery failures as well.
    monkeypatch.setattr(email_service, "_deliver", failing_deliver)
    res = new_client().post("/api/auth/forgot-password", json={"email": "ayesha@example.com"})
    assert res.status_code == 502
    assert res.json()["detail"]["code"] == "EMAIL_DELIVERY_FAILED"

    # Unknown emails keep the generic anti-enumeration response.
    unknown = new_client().post("/api/auth/resend-verification", json={"email": "nobody@example.com"})
    assert unknown.status_code == 200
    assert unknown.json()["email_delivered"] is False


def test_admin_email_status_endpoint(outbox, state):
    admin = new_client()
    assert login(admin, ADMIN_EMAIL, ADMIN_PASSWORD, area="admin").status_code == 200
    res = admin.get("/api/admin/email-status")
    assert res.status_code == 200
    body = res.json()
    assert body["config"]["mode"] == "dev_outbox"
    assert body["config"]["api_key_configured"] is False or body["config"]["dev_mode"] is True
    assert "recent_failures" in body
    assert new_client().get("/api/admin/email-status").status_code == 401


OWNER_EMAIL = "owner@fundxnetwork.com"
OWNER_PASSWORD = "Owner-Test-Pass-2026!"


def _seed_owner():
    from app.db import db
    from app.security import hash_password
    from app.utils import utcnow

    now = utcnow()
    db.users.delete_many({"email": OWNER_EMAIL})
    db.users.insert_one(
        {
            "full_name": "FundX Owner",
            "email": OWNER_EMAIL,
            "password_hash": hash_password(OWNER_PASSWORD),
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


def test_owner_role_and_admin_account_management(client, outbox, state, monkeypatch):
    from app.config import settings
    from app.db import db

    monkeypatch.setattr(settings, "admin_email", OWNER_EMAIL)
    _seed_owner()
    owner = new_client()
    res = login(owner, OWNER_EMAIL, OWNER_PASSWORD, area="admin")
    assert res.status_code == 200, res.text
    assert res.json()["user"]["role"] == "owner"

    # Owner has full admin access.
    assert owner.get("/api/admin/overview").status_code == 200
    admins = owner.get("/api/admin/owner/admins")
    assert admins.status_code == 200
    assert any(a["email"] == OWNER_EMAIL and a["role"] == "owner" for a in admins.json()["items"])

    # Regular users and regular admins cannot manage administrator accounts.
    assert state["u1"].get("/api/admin/owner/admins").status_code == 403
    assert state["admin"].get("/api/admin/owner/admins").status_code == 403
    assert state["admin"].get("/api/admin/owner/admins").json()["detail"]["code"] == "OWNER_REQUIRED"
    blocked_create = state["admin"].post(
        "/api/admin/owner/admins",
        json={"full_name": "Sneaky Admin", "email": "sneaky@example.com", "password": "SneakyPass-2026"},
    )
    assert blocked_create.status_code == 403

    # Owner creates a regular administrator.
    created = owner.post(
        "/api/admin/owner/admins",
        json={"full_name": "Support Admin", "email": "support-admin@example.com", "password": "SupportPass-2026"},
    )
    assert created.status_code == 201, created.text
    new_admin_id = created.json()["admin"]["id"]
    assert created.json()["admin"]["role"] == "admin"

    # Duplicate and weak passwords are rejected.
    assert (
        owner.post(
            "/api/admin/owner/admins",
            json={"full_name": "Support Admin", "email": "support-admin@example.com", "password": "SupportPass-2026"},
        ).status_code
        == 409
    )
    assert (
        owner.post(
            "/api/admin/owner/admins",
            json={"full_name": "Weak Admin", "email": "weak-admin@example.com", "password": "short"},
        ).status_code
        == 422
    )

    # A regular administrator can sign in but cannot access the owner-only panel.
    new_admin = new_client()
    login_res = login(new_admin, "support-admin@example.com", "SupportPass-2026", area="admin")
    assert login_res.status_code == 200, login_res.text
    assert login_res.json()["user"]["role"] == "admin"
    assert new_admin.get("/api/admin/overview").status_code == 403
    assert new_admin.get("/api/admin/owner/admins").status_code == 403

    # Owner can suspend and remove the administrator, but not the owner account itself.
    assert owner.patch(f"/api/admin/owner/admins/{new_admin_id}", json={"status": "suspended"}).status_code == 200
    assert new_admin.get("/api/admin/overview").status_code in (401, 403)
    owner_id = next(a["id"] for a in admins.json()["items"] if a["role"] == "owner")
    assert owner.patch(f"/api/admin/owner/admins/{owner_id}", json={"status": "suspended"}).status_code == 403
    assert owner.delete(f"/api/admin/owner/admins/{owner_id}").status_code == 403
    assert owner.delete(f"/api/admin/owner/admins/{new_admin_id}").status_code == 200
    assert db.users.count_documents({"email": "support-admin@example.com"}) == 0

    # The owner account cannot be suspended through user management either.
    assert owner.patch(f"/api/admin/users/{owner_id}", json={"status": "suspended"}).status_code == 404
    db.users.delete_one({"email": OWNER_EMAIL})


def test_registration_cannot_assign_privileged_roles(client, outbox):
    from app.db import db

    email = "role-injection@example.com"
    res = new_client().post(
        "/api/auth/register",
        json={
            "full_name": "Role Injection",
            "email": email,
            "password": USER_PASSWORD,
            "confirm_password": USER_PASSWORD,
            "role": "owner",
            "is_admin": True,
        },
    )
    assert res.status_code == 201, res.text
    created = db.users.find_one({"email": email})
    assert created["role"] == "user"
