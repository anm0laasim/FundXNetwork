import os
import secrets

# Configure the app for an isolated test database before importing it.
os.environ["MONGODB_DB_NAME"] = "fundx_network_test"
os.environ["JWT_SECRET"] = "test-secret-" + secrets.token_hex(16)
os.environ["EMAIL_DEV_MODE"] = "true"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["SEED_DATA"] = "true"
os.environ["ADMIN_EMAIL"] = "admin@fundxnetwork.com"
os.environ["ADMIN_PASSWORD"] = "Admin-Test-Pass-2026!"
os.environ["ADMIN_NAME"] = "Test Admin"
os.environ["UPLOAD_DIR"] = "/tmp/fundx-test-uploads"
os.environ["STORAGE_BACKEND"] = "local"
os.environ["FRONTEND_URL"] = "https://fundx.test"

import pytest
from fastapi.testclient import TestClient

from app import email_service
from app.db import clear_database
from app.main import app


@pytest.fixture(scope="session")
def outbox():
    sent: list[dict] = []

    def fake_deliver(to, subject, html_body):
        sent.append({"to": to, "subject": subject, "html": html_body})
        return "logged", None, None

    email_service._deliver = fake_deliver
    return sent


@pytest.fixture(scope="session")
def client(outbox):
    clear_database()
    with TestClient(app) as test_client:
        yield test_client
    clear_database()


@pytest.fixture(scope="session")
def state():
    return {}
