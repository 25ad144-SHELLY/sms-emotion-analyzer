"""Signing up, logging in and out, on a real PostgreSQL database. Every person here is made up."""

from __future__ import annotations

import logging
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.models import RevokedToken, User
from helpers import ANA, BEN, COOKIE, HEADERS, PASSWORD, SECRET, SITE, browser, code, login, me, signup

# Signing up

def test_signup_creates_the_account_and_logs_in(app, db):
    c = browser(app)
    reply = signup(c, ANA | {"full_name": "  Ana   Example "})
    assert reply.status_code == 201
    user = db.scalars(select(User)).one()
    assert reply.json() == {"id": str(user.id), "full_name": "Ana Example", "email": "ana@example.com", "save_history": True}
    assert me(c).json() == reply.json()
    assert user.password_hash.startswith("$argon2id$v=19$m=19456,t=2,p=1$")
    assert PASSWORD not in user.password_hash


def test_the_cookie_is_locked_down(app):
    reply = signup(browser(app))
    name, _, rest = reply.headers["set-cookie"].partition("=")
    assert name == COOKIE
    assert {p.strip().lower() for p in rest.split(";")[1:]} == {"httponly", "secure", "samesite=lax", "path=/", "max-age=28800"}
    assert reply.headers["cache-control"] == "no-store"
    assert rest.split(";")[0] not in reply.text


def test_plain_http_needs_the_explicit_setting(make_app):
    with TestClient(app := make_app(cookie_secure=False)):
        c = browser(app, base_url="http://127.0.0.1")
        cookie = signup(c).headers["set-cookie"].lower()
        assert cookie.startswith("emotis_session=") and "secure" not in cookie and "httponly" in cookie
        assert me(c).status_code == 200


@pytest.mark.parametrize("email", ["ana@example.com", "ANA@Example.com", " ana@example.com "])
def test_an_email_can_only_be_used_once(app, db, email):
    signup(browser(app))
    second = browser(app)
    assert code(signup(second, BEN | {"email": email})) == (409, "email_taken")
    assert me(second).status_code == 401
    assert db.scalars(select(User.full_name)).all() == ["Ana Example"]


def test_simultaneous_signups_make_one_account(app, db):
    with ThreadPoolExecutor(6) as pool:
        codes = sorted(pool.map(lambda _: signup(browser(app)).status_code, range(6)))
    assert codes == [201] + [409] * 5
    assert db.scalar(select(func.count()).select_from(User)) == 1


@pytest.mark.parametrize(("change", "message"), [
    ({"email": "secret-text"}, "email: must be a valid email address"),
    ({"email": "secret text@example.com"}, "email: must be a valid email address"),
    ({"email": "Ana <secret@example.com>"}, "email: must be a valid email address"),
    ({"email": ""}, "email: must be a valid email address"),
    ({"email": "a" * 400}, "email: String should have at most 320 characters"),
    ({"password": "secret123"}, "password: String should have at least 10 characters"),
    ({"password": "secret" * 30}, "password: String should have at most 128 characters"),
    ({"full_name": "   "}, "full_name: must be a name without special control characters"),
    ({"full_name": "secret\x00"}, "full_name: must be a name without special control characters"),
    ({"full_name": "secret" * 20}, "full_name: String should have at most 100 characters"),
    ({"is_admin": "secret"}, "The body contains an unknown field."),
    ({"password": None}, "password: Input should be a valid string"),
])
def test_bad_signups_are_refused_without_repeating_them(app, db, change, message):
    reply = signup(browser(app), ANA | change)
    assert code(reply) == (422, "invalid_input")
    assert reply.json()["error"]["message"] == message
    assert "secret" not in reply.text
    assert db.scalar(select(func.count()).select_from(User)) == 0


# Logging in

def test_login(app):
    signup(browser(app))
    c = browser(app)
    assert me(c).status_code == 401
    reply = login(c, email="ANA@example.com")
    assert reply.status_code == 200
    assert me(c).json() == reply.json()
    assert reply.json()["email"] == "ana@example.com"


def test_wrong_password_and_unknown_email_look_the_same(app, monkeypatch):
    signup(browser(app))
    checked = []
    verify = PasswordHasher.verify
    monkeypatch.setattr(PasswordHasher, "verify", lambda self, stored, given: checked.append(stored) or verify(self, stored, given))
    c = browser(app)
    wrong, unknown = login(c, password="wrong password"), login(c, BEN)
    assert code(wrong) == (401, "wrong_credentials")
    assert (unknown.status_code, unknown.content) == (wrong.status_code, wrong.content)
    # An unknown email costs the same work: a full check against a different hash of the same strength.
    assert [h.split("$")[1:4] for h in checked] == [["argon2id", "v=19", "m=19456,t=2,p=1"]] * 2
    assert checked[0] != checked[1]
    assert "set-cookie" not in wrong.headers and me(c).status_code == 401


def test_an_invalid_email_cannot_log_in(app):
    assert code(login(browser(app), email="not an email")) == (422, "invalid_input")


def test_an_older_kind_of_hash_is_renewed_at_login(app, db):
    signup(browser(app))
    user = db.scalars(select(User)).one()
    user.password_hash = old = PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1).hash(PASSWORD)
    db.commit()
    assert login(browser(app)).status_code == 200
    db.refresh(user)
    assert user.password_hash != old and "m=19456" in user.password_hash
    assert login(browser(app)).status_code == 200


# Sessions

def test_two_people_each_see_their_own_account(app):
    ana, ben = browser(app), browser(app)
    signup(ana), signup(ben, BEN)
    assert (me(ana).json()["email"], me(ben).json()["email"]) == ("ana@example.com", "ben@example.com")


def forged(**changes):
    now = datetime.now(UTC)
    return {"sub": str(uuid.uuid4()), "jti": str(uuid.uuid4()), "iat": now, "exp": now + timedelta(hours=1)} | changes


@pytest.mark.parametrize("kind", ["none", "garbage", "other secret", "unsigned", "expired", "no expiry", "no id", "bad ids",
                                  "unknown user", "altered"])
def test_only_our_own_valid_tokens_count(app, kind):
    c = browser(app)
    user_id = signup(c).json()["id"]
    good = c.cookies[COOKIE]
    claims = forged(sub=user_id)
    without = lambda name: {k: v for k, v in claims.items() if k != name}  # noqa: E731
    sign = lambda body, key=SECRET: jwt.encode(body, key, algorithm="HS256")  # noqa: E731
    token = {
        "none": "", "garbage": "abc", "other secret": sign(claims, "y" * 40), "unsigned": jwt.encode(claims, None, "none"),
        "expired": sign(claims | {"exp": datetime.now(UTC) - timedelta(seconds=1)}), "no expiry": sign(without("exp")),
        "no id": sign(without("jti")), "bad ids": sign(claims | {"sub": "1 OR 1=1"}), "unknown user": sign(forged()),
        "altered": good[:-10] + ("A" if good[-10] != "A" else "B") + good[-9:],
    }[kind]
    assert code(browser(app, Cookie=f"{COOKIE}={token}").get("/api/auth/me")) == (401, "not_authenticated")
    # The same construction with nothing wrong does work, so the refusals above are for the right reason.
    assert me(browser(app, Cookie=f"{COOKIE}={sign(claims)}")).status_code == 200


def test_a_deleted_account_is_logged_out(app, db):
    c = browser(app)
    signup(c)
    db.execute(delete(User))
    db.commit()
    assert me(c).status_code == 401


def test_logout_ends_this_session_even_for_a_copied_token(app):
    laptop, phone = browser(app), browser(app)
    signup(laptop), login(phone)
    thief = browser(app, Cookie=f"{COOKIE}={laptop.cookies[COOKIE]}")
    assert me(thief).status_code == 200
    reply = laptop.post("/api/auth/logout")
    assert reply.status_code == 204
    assert COOKIE not in laptop.cookies
    assert (me(laptop).status_code, me(thief).status_code, me(phone).status_code) == (401, 401, 200)
    assert login(laptop).status_code == 200 and me(laptop).status_code == 200


def test_logout_can_be_repeated_and_tidies_up(app, db):
    db.add(RevokedToken(jti=uuid.uuid4(), expires_at=datetime.now(UTC) - timedelta(days=1)))
    db.commit()
    c = browser(app)
    signup(c)
    copy = browser(app, Cookie=f"{COOKIE}={c.cookies[COOKIE]}")
    assert [x.post("/api/auth/logout").status_code for x in (c, copy, c)] == [204] * 3
    assert db.scalar(select(func.count()).select_from(RevokedToken)) == 1  # the old one is gone


# Forged requests

@pytest.mark.parametrize("path", ["signup", "login", "logout"])
@pytest.mark.parametrize("headers", [
    {}, {"X-EMOTIS-Request": "1"}, {"Origin": SITE}, HEADERS | {"Origin": "https://evil.example.com"},
    HEADERS | {"Origin": "null"}, HEADERS | {"Origin": SITE + ".evil.com"}, HEADERS | {"X-EMOTIS-Request": ""},
])
def test_requests_from_other_websites_are_refused(app, db, path, headers):
    c = browser(app)
    signup(c)
    attack = TestClient(app, base_url="https://127.0.0.1", cookies={COOKIE: c.cookies[COOKIE]}, headers=headers)
    body = {"signup": BEN, "login": {"email": ANA["email"], "password": PASSWORD}, "logout": None}[path]
    reply = attack.post(f"/api/auth/{path}", json=body)
    assert code(reply) == (403, "forbidden_origin")
    assert "set-cookie" not in reply.headers
    assert me(c).status_code == 200
    assert db.scalar(select(func.count()).select_from(User)) == 1


# Limits

def test_guessing_one_account_is_slowed_down(make_app):
    with TestClient(app := make_app(login_email_rate_limit=3)):
        signup(browser(app)), signup(browser(app), BEN)
        c = browser(app)
        assert [login(c, password="wrong password").status_code for _ in range(4)] == [401, 401, 401, 429]
        refused = login(c, email="ANA@example.com")
        assert code(refused) == (429, "rate_limited")
        assert 1 <= int(refused.headers["retry-after"]) <= 60
        assert login(c, BEN).status_code == 200


@pytest.mark.parametrize("path", ["signup", "login"])
def test_one_address_is_limited(make_app, path):
    with TestClient(app := make_app(**{f"{path}_rate_limit": 2})):
        c = browser(app)
        codes = [c.post(f"/api/auth/{path}", json={}).status_code for _ in range(3)]
        assert codes == [422, 422, 429]
        assert me(c).status_code == 401


# Setup and failures

@pytest.mark.parametrize(("settings", "named"), [
    ({}, "DATABASE_URL and EMOTIS_JWT_SECRET"), ({"jwt_secret": SECRET}, "DATABASE_URL"),
    ({"database_url": "postgresql://u:hidden@h/d"}, "EMOTIS_JWT_SECRET")])
def test_the_server_does_not_start_without_its_secrets(settings, named):
    with pytest.raises(RuntimeError, match=f"^{named} must be set") as caught:
        with TestClient(create_app(Settings(accounts_required=True, **settings))):
            pass
    assert "hidden" not in str(caught.value)


def test_settings(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:hidden@h/d")
    monkeypatch.setenv("EMOTIS_JWT_SECRET", SECRET)
    monkeypatch.delenv("EMOTIS_COOKIE_SECURE", raising=False)
    s = Settings.from_env()
    assert s.accounts_required and s.cookie_secure
    assert SECRET not in repr(s) and "hidden" not in repr(s)
    monkeypatch.setenv("EMOTIS_COOKIE_SECURE", "no")
    with pytest.raises(ValueError):
        Settings.from_env()
    with pytest.raises(ValueError, match="at least 32") as caught:
        Settings(jwt_secret="tooshort")
    assert "tooshort" not in str(caught.value)


def test_without_accounts_only_the_health_check_works():
    with TestClient(app := create_app(Settings(allowed_origins=(SITE,)))):
        c = browser(app)
        for reply in (me(c), c.get("/api/history"), c.post("/api/predict", json={"text": "hi"})):
            assert code(reply) == (503, "accounts_unavailable")
        assert c.get("/api/health").status_code == 200


def test_an_unreachable_database_is_reported_without_details(caplog):
    settings = Settings(database_url="postgresql://someone:hidden@127.0.0.1:1/d", jwt_secret=SECRET, allowed_origins=(SITE,))
    with caplog.at_level(logging.DEBUG), TestClient(app := create_app(settings)):
        reply = login(browser(app))
    assert code(reply) == (503, "database_unavailable")
    for private in ("someone", "hidden", ANA["email"], PASSWORD):
        assert private not in reply.text and private not in caplog.text


def test_nothing_private_is_logged(app, caplog):
    with caplog.at_level(logging.DEBUG):
        c = browser(app)
        signup(c), signup(c), login(c, password="wrong password"), login(c)
        token = c.cookies[COOKIE]
        c.post("/api/auth/logout")
    for private in (ANA["email"], ANA["full_name"], PASSWORD, "wrong password", token):
        assert private not in caplog.text


@pytest.mark.parametrize("path", ["/api/auth/me", "/api/history", "/api/health", "/api/nothing"])
def test_no_reply_may_be_kept_by_a_cache_not_even_an_error(app, path):
    reply = browser(app).get(path)
    assert reply.headers["cache-control"] == "no-store"
