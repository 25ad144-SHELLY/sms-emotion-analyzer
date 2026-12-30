"""Each user's own history, on a real PostgreSQL database. Every person and message here is made up."""

from __future__ import annotations

import json
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from backend.app import schemas
from backend.app.config import REPO_ROOT
from backend.app.history import MAX_FILES, MAX_MESSAGES, trust_of
from backend.app.models import BatchRecord, SavedPrediction, User
from helpers import ANA, BEN, COOKIE, HEADERS, browser, code, login, me, signup

ZERO = {e: {"count": 0, "sure": 0} for e in ("sadness", "joy", "love", "anger", "fear", "surprise", "neutral")}
WEEK = {"name": "week.csv", "skipped": 1, "emotions": ZERO | {"joy": {"count": 3, "sure": 2}, "fear": {"count": 2, "sure": 2}}}
NOW = datetime.now(UTC)
NO_LOGIN_NEEDED = {("get", "/api/health"), ("post", "/api/auth/signup"), ("post", "/api/auth/login"), ("post", "/api/auth/logout")}


def predict(client, text):
    return client.post("/api/predict", json={"text": text})


def history(client):
    reply = client.get("/api/history")
    assert reply.status_code == 200
    return reply.json()


def texts(client):
    return [m["text"] for m in history(client)["messages"]]


@pytest.fixture
def ana(app):
    c = browser(app)
    signup(c)
    return c


@pytest.fixture
def ben(app):
    c = browser(app)
    signup(c, BEN)
    return c


@pytest.fixture
def both(ana, ben):
    """Two people with one message and one file each."""
    for client, name in ((ana, "ana"), (ben, "ben")):
        assert predict(client, f"I am happy, says {name}").status_code == 200
        assert client.post("/api/history/files", json=WEEK | {"name": f"{name}.csv"}).json() == {"saved": True}
    return ana, ben


# Nobody reaches anyone else's records

def test_each_person_sees_only_their_own(both):
    for client, name in zip(both, ("ana", "ben"), strict=True):
        h = history(client)
        assert [m["text"] for m in h["messages"]] == [f"I am happy, says {name}"]
        assert [f["name"] for f in h["files"]] == [f"{name}.csv"]


@pytest.mark.parametrize("kind", ["messages", "files"])
def test_someone_elses_entry_cannot_be_deleted(both, kind):
    ana, ben = both
    target = history(ana)[kind][0]["id"]
    before = history(ana)
    stolen = ben.delete(f"/api/history/{kind}/{target}")
    missing = ben.delete(f"/api/history/{kind}/{uuid.uuid4()}")
    assert code(stolen) == (404, "not_found")
    assert stolen.content == missing.content  # so ids cannot be tested for existence
    assert history(ana) == before
    assert ana.delete(f"/api/history/{kind}/{target}").status_code == 204
    assert history(ana)[kind] == []


def test_an_id_only_works_for_its_own_kind(both):
    ana, _ = both
    h = history(ana)
    assert ana.delete(f"/api/history/files/{h['messages'][0]['id']}").status_code == 404
    assert ana.delete(f"/api/history/messages/{h['files'][0]['id']}").status_code == 404
    assert history(ana) == h


def test_clearing_and_settings_touch_only_your_own(both):
    ana, ben = both
    before = history(ana)
    assert ben.delete("/api/history").status_code == 204
    assert ben.patch("/api/auth/me", json={"save_history": False}).json()["save_history"] is False
    assert history(ben) == {"saving": False, "messages": [], "files": []}
    assert history(ana) == before and before["saving"] is True


def test_the_same_message_or_file_replaces_only_your_own(ana, ben):
    for client in (ana, ben, ana):
        predict(client, "I am happy")
        client.post("/api/history/files", json=WEEK)
    for client in (ana, ben):
        assert (texts(client), len(history(client)["files"])) == (["I am happy"], 1)


def test_the_limits_count_per_person(ana, ben, db):
    predict(ben, "I am happy"), ben.post("/api/history/files", json=WEEK)
    fill(db, ANA, messages=MAX_MESSAGES, files=MAX_FILES)
    predict(ana, "newest"), ana.post("/api/history/files", json=WEEK)
    h = history(ana)
    assert (len(h["messages"]), h["messages"][0]["text"], h["messages"][-1]["text"]) == (200, "newest", "old 198")
    assert (len(h["files"]), h["files"][0]["name"], h["files"][-1]["name"]) == (50, "week.csv", "old 48")
    assert (len(history(ben)["messages"]), len(history(ben)["files"])) == (1, 1)
    assert db.scalar(select(func.count()).select_from(SavedPrediction)) == MAX_MESSAGES + 1


def test_a_user_id_in_the_request_is_never_used(both, db):
    ana, ben = both
    ana_id = me(ana).json()["id"]
    before = history(ana)
    assert history(ben)["messages"] == ben.get("/api/history", params={"user_id": ana_id}).json()["messages"]
    assert ben.get("/api/history", headers={"X-User-Id": ana_id}).json() == history(ben)
    for path, body in (("/api/predict", {"text": "mine"}), ("/api/history/files", WEEK),
                       ("/api/history/import", {"messages": [], "files": []})):
        assert code(ben.post(path, json=body | {"user_id": ana_id})) == (422, "invalid_input")
    ben.delete("/api/history", params={"user_id": ana_id})
    assert history(ana) == before


def test_people_working_at_the_same_time_stay_apart(ana, ben):
    jobs = [(c, f"{name} {i}") for i in range(12) for c, name in ((ana, "ana"), (ben, "ben"))]
    with ThreadPoolExecutor(8) as pool:
        assert {r.status_code for r in pool.map(lambda j: predict(*j), jobs)} == {200}
    assert sorted(texts(ana)) == sorted(f"ana {i}" for i in range(12))
    assert sorted(texts(ben)) == sorted(f"ben {i}" for i in range(12))


# Every endpoint is protected

def endpoints(app):
    return {(method, path) for path, methods in app.openapi()["paths"].items() for method in methods}


def test_everything_else_needs_a_login(app, both):
    outsider, stale = browser(app), browser(app)
    login(stale)
    stale_copy = browser(app, Cookie=f"{COOKIE}={stale.cookies[COOKIE]}")
    stale.post("/api/auth/logout")
    checked = endpoints(app) - NO_LOGIN_NEEDED
    assert len(checked) == 11 and NO_LOGIN_NEEDED <= endpoints(app)
    for method, path in checked:
        for client in (outsider, stale_copy):
            reply = client.request(method, path.replace("{item_id}", str(uuid.uuid4())), json={})
            assert code(reply) == (401, "not_authenticated"), (method, path)
    assert [len(history(c)["messages"]) for c in both] == [1, 1]


def test_every_change_refuses_other_websites(app, both):
    ana, _ = both
    before = history(ana)
    for method, path in endpoints(app) - {("get", p) for _, p in endpoints(app)}:
        for headers in ({}, HEADERS | {"Origin": "https://evil.example.com"}, {"Origin": HEADERS["Origin"]}):
            attack = TestClient(app, base_url="https://127.0.0.1", cookies={COOKIE: ana.cookies[COOKIE]}, headers=headers)
            reply = attack.request(method, path.replace("{item_id}", before["messages"][0]["id"]), json={})
            assert code(reply) == (403, "forbidden_origin"), (method, path)
    assert history(ana) == before


# Saving

def test_a_prediction_is_saved_with_the_answer_that_was_given(ana, db):
    start = datetime.now(UTC)
    answer = predict(ana, "I can't be happy").json()
    saved = history(ana)["messages"][0]
    assert saved == {
        "id": saved["id"], "created_at": saved["created_at"],
        "received_at": saved["received_at"], "analyzed_at": saved["analyzed_at"],
        "text": "I can't be happy", "emotion": answer["emotion"], "trust": "negated",
        "margin": answer["confidence"]["margin"],
    }
    received = datetime.fromisoformat(saved["received_at"])
    analyzed = datetime.fromisoformat(saved["analyzed_at"])
    assert received == datetime.fromisoformat(answer["received_at"])
    assert analyzed == datetime.fromisoformat(answer["analyzed_at"])
    assert received.utcoffset() is not None and analyzed.utcoffset() is not None
    assert start - timedelta(seconds=5) <= received <= analyzed <= datetime.now(UTC) + timedelta(seconds=5)
    assert start - timedelta(seconds=5) < datetime.fromisoformat(saved["created_at"]) < datetime.now(UTC) + timedelta(seconds=5)
    row = db.scalars(select(SavedPrediction)).one()
    assert str(row.user_id) == me(ana).json()["id"]
    assert row.received_at == received and row.analyzed_at == analyzed


def test_batch_predict_shares_received_at_and_tracks_individual_analyzed_at(ana, db):
    start = datetime.now(UTC)
    reply = ana.post("/api/batch-predict", json={"texts": ["I am happy", "I am sad", "I am angry"]})
    assert reply.status_code == 200
    results = reply.json()["results"]
    assert len(results) == 3
    received_values = {r["received_at"] for r in results}
    assert len(received_values) == 1
    received = datetime.fromisoformat(results[0]["received_at"])
    analyzed_times = [datetime.fromisoformat(r["analyzed_at"]) for r in results]
    assert received.utcoffset() is not None
    assert start - timedelta(seconds=5) <= received <= analyzed_times[0] <= analyzed_times[1] <= analyzed_times[2]
    assert analyzed_times[2] <= datetime.now(UTC) + timedelta(seconds=5)
    assert db.scalar(select(func.count()).select_from(SavedPrediction)) == 0


@pytest.mark.parametrize(("reasons", "trust"), [
    ([], "confident"), (["low_margin"], "uncertain"), (["possible_negation"], "negated"),
    (["low_margin", "possible_negation"], "uncertain"), (["no_known_words", "low_margin"], "uncertain")])
def test_trust_follows_the_website(reasons, trust):
    prediction = {"uncertainty_reasons": reasons, "warnings": ["possible_negation"] * ("possible_negation" in reasons),
                  "status": "uncertain" if reasons else "confident"}
    assert trust_of(prediction) == trust


def test_explain_and_batch_save_nothing(ana):
    assert ana.post("/api/explain", json={"text": "I am happy"}).status_code == 200
    assert ana.post("/api/batch-predict", json={"texts": ["I am happy", "I am sad"]}).status_code == 200
    assert history(ana) == {"saving": True, "messages": [], "files": []}


def test_a_repeated_message_moves_to_the_top(ana):
    for text in ("first", "second", " \u00a0first\n"):
        predict(ana, text)
    assert texts(ana) == [" \u00a0first\n", "second"]


def test_a_changed_file_is_a_new_entry(ana):
    changed = WEEK | {"emotions": WEEK["emotions"] | {"joy": {"count": 3, "sure": 3}}}
    for body in (WEEK, WEEK, changed, WEEK | {"skipped": 0}, WEEK | {"name": "other.csv"}):
        assert ana.post("/api/history/files", json=body).json() == {"saved": True}
    files = history(ana)["files"]
    assert [(f["name"], f["skipped"]) for f in files] == [("other.csv", 1), ("week.csv", 0), ("week.csv", 1), ("week.csv", 1)]
    assert files[-1]["emotions"] == WEEK["emotions"]


def test_file_totals_are_stored_as_the_table_describes(ana, db):
    ana.post("/api/history/files", json=WEEK)
    row = db.scalars(select(BatchRecord)).one()
    assert (row.filename, row.total_messages, row.uncertain_count, row.skipped_count) == ("week.csv", 5, 1, 1)


def test_nothing_is_saved_while_saving_is_off(ana):
    predict(ana, "before")
    ana.patch("/api/auth/me", json={"save_history": False})
    assert predict(ana, "private").status_code == 200
    assert ana.post("/api/history/files", json=WEEK).json() == {"saved": False}
    assert history(ana)["saving"] is False and texts(ana) == ["before"]
    ana.patch("/api/auth/me", json={"save_history": True})
    predict(ana, "after")
    assert texts(ana) == ["after", "before"]


def test_text_the_database_cannot_hold_is_still_saved(ana):
    assert predict(ana, "happy\x00 day 😭 '; DROP TABLE users; --").status_code == 200
    assert texts(ana) == ["happy\ufffd day 😭 '; DROP TABLE users; --"]
    assert me(ana).status_code == 200


def test_the_same_message_at_the_same_time_is_kept_once(ana):
    with ThreadPoolExecutor(6) as pool:
        assert {r.status_code for r in pool.map(lambda _: predict(ana, "I am happy"), range(12))} == {200}
    assert texts(ana) == ["I am happy"]


def test_a_failed_prediction_saves_nothing(app, ana, monkeypatch):
    def fail(text):
        raise RuntimeError
    with monkeypatch.context() as m:
        m.setattr(app.state.service, "predict", fail)
        assert predict(ana, "hello").status_code == 500
    assert predict(ana, " ").status_code == 422
    assert texts(ana) == []


@pytest.mark.parametrize("item", ["1", "x' OR '1'='1", "00000000"])
def test_strange_ids_are_simply_not_found(ana, item):
    assert code(ana.delete(f"/api/history/messages/{item}")) == (404, "not_found")


@pytest.mark.parametrize("change", [
    {"name": ""}, {"name": "x" * 256}, {"skipped": -1}, {"skipped": 1.5}, {"messages": ["secret"]}, {"emotions": {}},
    {"emotions": ZERO | {"bored": {"count": 1, "sure": 1}}}, {"emotions": ZERO | {"joy": {"count": 1, "sure": 2}}},
    {"emotions": ZERO | {"joy": {"count": 10**12, "sure": 0}}}, {"emotions": ZERO | {"joy": {"count": "1", "sure": 0}}},
])
def test_impossible_files_are_refused(ana, change):
    reply = ana.post("/api/history/files", json=WEEK | change)
    assert code(reply) == (422, "invalid_input") and "secret" not in reply.text
    assert history(ana)["files"] == []


def test_errors_name_the_nested_field(ana):
    reply = ana.post("/api/history/files", json=WEEK | {"emotions": ZERO | {"joy": {"count": 1, "sure": 2}}})
    assert reply.json()["error"]["message"] == "emotions.joy: sure must not be larger than count"


@pytest.mark.parametrize("body", [{}, {"save_history": "yes"}, {"save_history": None}, {"save_history": True, "email": "x@example.com"}])
def test_only_the_saving_setting_can_be_changed(ana, body):
    assert code(ana.patch("/api/auth/me", json=body)) == (422, "invalid_input")
    assert me(ana).json()["email"] == ANA["email"]


# Bringing in the history an older version kept in the browser

def old(text, days):
    return {"text": text, "created_at": (NOW - timedelta(days=days)).isoformat()}


def old_file(days, **changes):
    return WEEK | {"created_at": (NOW - timedelta(days=days)).isoformat()} | changes


def bring_in(client, messages=(), files=()):
    return client.post("/api/history/import", json={"messages": list(messages), "files": list(files)})


def test_import_keeps_dates_and_can_be_repeated(ana, ben):
    answer = predict(ana, "I am happy").json()
    messages = [old("I am happy", 9), old("I'm furious", 3), old("I'm furious ", 5), old("I am sad", 4)]
    files = [old_file(2), old_file(6), old_file(1, name="b.csv")]
    assert bring_in(ana, messages, files).json() == {"messages": 2, "files": 2}
    h = history(ana)
    assert [m["text"] for m in h["messages"]] == ["I am happy", "I'm furious", "I am sad"]
    assert datetime.fromisoformat(h["messages"][1]["created_at"]) == NOW - timedelta(days=3)
    assert h["messages"][1]["received_at"] is None and h["messages"][1]["analyzed_at"] is None
    assert h["messages"][2]["received_at"] is None and h["messages"][2]["analyzed_at"] is None
    assert [m["emotion"] for m in h["messages"]] == [answer["emotion"], "anger", "sadness"]
    assert [f["name"] for f in h["files"]] == ["b.csv", "week.csv"]
    assert bring_in(ana, messages, files).json() == {"messages": 0, "files": 0}
    assert history(ana) == h
    assert history(ben)["messages"] == []


def test_import_never_pushes_out_newer_entries(ana, db):
    fill(db, ANA, messages=MAX_MESSAGES - 1, files=0)
    assert bring_in(ana, [old("older a", 400), old("older b", 500)]).json() == {"messages": 1, "files": 0}
    assert len(texts(ana)) == MAX_MESSAGES and texts(ana)[-1] == "older a"


def test_import_refuses_bad_entries_as_a_whole(ana):
    good = old("fine", 1)
    for bad in (good | {"emotion": "joy"}, good | {"text": " "}, good | {"created_at": "2026-01-01T00:00:00"},
                good | {"created_at": "1999-01-01T00:00:00Z"}, good | {"created_at": "soon"}):
        assert code(bring_in(ana, [good, bad])) == (422, "invalid_input")
    assert code(bring_in(ana, [old(str(i), 1) for i in range(201)])) == (422, "invalid_input")
    assert texts(ana) == []


def test_imported_dates_are_never_in_the_future(ana):
    bring_in(ana, [old("from a wrong clock", -30)])
    assert datetime.fromisoformat(history(ana)["messages"][0]["created_at"]) <= datetime.now(UTC) + timedelta(seconds=5)


def test_import_shares_the_batch_limit(make_app):
    with TestClient(app := make_app(batch_rate_limit=2)):
        c = browser(app)
        signup(c)
        c.post("/api/batch-predict", json={"texts": ["hi"]})
        assert [bring_in(c).status_code for _ in range(2)] == [200, 429]


# Agreement with the website

def test_limits_match_the_website():
    source = (REPO_ROOT / "frontend" / "src" / "lib" / "history.ts").read_text(encoding="utf-8")
    assert re.findall(r"MAX_(?:MESSAGES|FILES) = (\d+)", source) == [str(MAX_MESSAGES), str(MAX_FILES)]
    fields = schemas.HistoryImport.model_json_schema()["properties"]
    assert (fields["messages"]["maxItems"], fields["files"]["maxItems"]) == (MAX_MESSAGES, MAX_FILES)


def test_history_is_not_cached_and_shows_nothing_internal(both):
    reply = both[0].get("/api/history")
    assert reply.headers["cache-control"] == "no-store"
    assert "user_id" not in json.dumps(reply.json()) and "password" not in reply.text


def fill(db, person, messages, files):
    """Put older entries straight into the database."""
    user = db.scalars(select(User).where(User.email == person["email"])).one()
    at = lambda i: NOW - timedelta(days=1, minutes=i)  # noqa: E731
    db.add_all([SavedPrediction(user_id=user.id, message=f"old {i}", predicted_emotion="joy", confidence_status="confident",
                                margin=1.0, created_at=at(i)) for i in range(messages)])
    db.add_all([BatchRecord(user_id=user.id, filename=f"old {i}", total_messages=0, emotion_summary=ZERO, uncertain_count=0,
                            skipped_count=0, created_at=at(i)) for i in range(files)])
    db.commit()
