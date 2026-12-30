"""Shared by the tests. Every person and message here is made up."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.app.accounts import current_user
from backend.app.history import user_history
from backend.app.models import User
from backend.app.security import refuse_forged

SITE = "https://site.example.com"
HEADERS = {"Origin": SITE, "X-EMOTIS-Request": "1"}
SECRET = "only-for-tests-" + "x" * 32
COOKIE = "__Host-emotis_session"
PASSWORD = "correct horse battery"
ANA = {"full_name": "Ana Example", "email": "ana@example.com", "password": PASSWORD}
BEN = {"full_name": "Ben Example", "email": "ben@example.com", "password": "another long password"}


class NoHistory:
    def add_message(self, text, prediction, *, received_at=None, analyzed_at=None):
        return False


def without_accounts(app):
    """For tests of the predictions themselves: someone is logged in, there is no database and nothing is saved."""
    app.dependency_overrides |= {
        refuse_forged: lambda: None, current_user: lambda: User(full_name="Test", email="test@example.com"),
        user_history: NoHistory}
    return app


def browser(app, base_url="https://127.0.0.1", **headers):
    """Each browser has its own cookies."""
    return TestClient(app, base_url=base_url, headers=HEADERS | headers)


def signup(client, person=ANA):
    return client.post("/api/auth/signup", json=person)


def login(client, person=ANA, **changes):
    return client.post("/api/auth/login", json={"email": person["email"], "password": person["password"]} | changes)


def me(client):
    return client.get("/api/auth/me")


def code(reply):
    return reply.status_code, reply.json()["error"]["code"]
