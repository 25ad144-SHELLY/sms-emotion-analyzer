from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient

from backend.app.config import MAX_BATCH, MAX_TEXT_CHARS, Settings
from backend.app.main import create_app
from helpers import without_accounts
from ml.evaluation.metrics import EMOTION_ORDER

LOCAL = "http://127.0.0.1"
POSTS = ["/api/predict", "/api/batch-predict", "/api/explain"]


def body_for(path: str, text: object) -> dict:
    return {"texts": [text]} if path == "/api/batch-predict" else {"text": text}


def assert_error(response, status: int, code: str, message: str = "") -> None:
    assert response.status_code == status
    error = response.json()["error"]
    assert set(response.json()) == {"error"} and set(error) == {"code", "message"}
    assert error["code"] == code and message in error["message"]


def test_predict(client):
    r = client.post("/api/predict", json={"text": "I'm happy"})
    assert r.status_code == 200
    data = r.json()
    assert set(data) == {
        "emotion", "runner_up", "status", "uncertainty_reasons", "warnings", "confidence", "scores",
        "received_at", "analyzed_at"}
    assert (data["emotion"], data["runner_up"], data["status"]) == ("joy", "anger", "confident")
    assert data["confidence"] == {"margin": pytest.approx(3.3133, abs=1e-4), "threshold": 0.648, "is_probability": False}
    assert set(data["scores"]) == set(EMOTION_ORDER)
    assert data["received_at"] is not None and data["analyzed_at"] is not None
    assert data["received_at"] <= data["analyzed_at"]


def test_batch_matches_single_predictions_in_order(client):
    texts = ["I'm happy", "asdfgh qwerty", "I'm happy", "I am so angry!", "😭"]
    data = client.post("/api/batch-predict", json={"texts": texts}).json()
    assert data["count"] == len(texts)
    assert len({r["received_at"] for r in data["results"]}) == 1
    core = lambda d: {k: v for k, v in d.items() if k not in ("received_at", "analyzed_at")}  # noqa: E731
    for i, (text, result) in enumerate(zip(texts, data["results"], strict=True)):
        assert result["received_at"] is not None and result["analyzed_at"] is not None
        assert result["received_at"] <= result["analyzed_at"]
        assert core(result) == {"index": i, **core(client.post("/api/predict", json={"text": text}).json())}


def test_explain(client):
    text = "I am so happy about my new job"
    data = client.post("/api/explain", json={"text": text, "top_n": 1}).json()
    assert len(data["terms"]) == 1 and data["omitted_terms"] == 7
    for e in EMOTION_ORDER:
        total = data["intercepts"][e] + data["terms"][0]["contributions"][e] + data["omitted_contributions"][e]
        assert total == pytest.approx(data["scores"][e], abs=1e-12)
    single = {k: v for k, v in client.post("/api/predict", json={"text": text}).json().items()
              if k not in ("received_at", "analyzed_at")}
    assert single.items() <= data.items()
    assert client.post("/api/explain", json={"text": text, "top_n": None}).json()["omitted_terms"] == 0


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "model_loaded": True, "model": "Linear SVM v2", "features": 256319,
                        "emotions": EMOTION_ORDER}


def test_going_back_to_v1():
    with TestClient(without_accounts(create_app(Settings(model="v1"))), base_url=LOCAL) as c:
        assert c.get("/api/health").json() == {"status": "ok", "model_loaded": True, "model": "Linear SVM", "features": 8218,
                                              "emotions": EMOTION_ORDER}
        for path in POSTS:
            assert c.post(path, json=body_for(path, "I'm happy")).status_code == 200
        assert c.post("/api/predict", json={"text": "I'm happy"}).json()["confidence"]["margin"] == pytest.approx(1.5692, abs=1e-4)


def test_limits_are_inclusive(client):
    assert client.post("/api/predict", json={"text": "a" * MAX_TEXT_CHARS}).status_code == 200
    assert client.post("/api/batch-predict", json={"texts": ["ok"] * MAX_BATCH}).status_code == 200
    assert_error(client.post("/api/batch-predict", json={"texts": ["ok"] * (MAX_BATCH + 1)}), 422, "invalid_input")
    assert_error(client.post("/api/batch-predict", json={"texts": []}), 422, "invalid_input")


@pytest.mark.parametrize("path", POSTS)
@pytest.mark.parametrize(("text", "message"), [
    ("", "must not be blank"), (" \n\t ", "must not be blank"), ("a" * (MAX_TEXT_CHARS + 1), "at most 2000"),
    (None, "string"), (5, "string"), (["hi"], "string"),
])
def test_invalid_text(client, path, text, message):
    assert_error(client.post(path, json=body_for(path, text)), 422, "invalid_input", message)


@pytest.mark.parametrize("path", POSTS)
def test_broken_unicode(client, path):
    raw = '{"texts": ["hi \\ud800"]}' if path == "/api/batch-predict" else '{"text": "hi \\ud800"}'
    r = client.post(path, content=raw, headers={"Content-Type": "application/json"})
    assert_error(r, 422, "invalid_input", "invalid Unicode")


def test_bad_batch_item_is_named(client):
    r = client.post("/api/batch-predict", json={"texts": ["fine", "fine", " "]})
    assert_error(r, 422, "invalid_input", "texts[2]: must not be blank")


@pytest.mark.parametrize("top_n", [0, -1, 1.5, "3", True])
def test_invalid_top_n(client, top_n):
    assert_error(client.post("/api/explain", json={"text": "hi", "top_n": top_n}), 422, "invalid_input", "top_n")


@pytest.mark.parametrize("content", ["", "{", "[]", "null", "{}", '"secretword"'])
@pytest.mark.parametrize("path", POSTS)
def test_bad_bodies(client, path, content):
    r = client.post(path, content=content, headers={"Content-Type": "application/json"})
    assert_error(r, 422, "invalid_input")


@pytest.mark.parametrize("payload", [
    {"text": "secretword " * 300}, {"text": ["secretword"]}, {"text": "hi", "secretword": 1}, {"text": "hi", "\ud800": 1},
])
def test_errors_never_repeat_the_input(client, payload):
    import json
    r = client.post("/api/predict", content=json.dumps(payload), headers={"Content-Type": "application/json"})
    assert_error(r, 422, "invalid_input")
    assert "secretword" not in r.text


def test_unknown_path_and_method(client):
    assert_error(client.get("/api/nothing"), 404, "not_found")
    assert_error(client.get("/api/predict"), 405, "method_not_allowed")


def test_model_not_loaded(tmp_path):
    with TestClient(without_accounts(create_app(Settings(models_dir=tmp_path))), base_url=LOCAL) as c:
        r = c.get("/api/health")
        assert r.status_code == 503 and r.json()["status"] == "unavailable" and not r.json()["model_loaded"]
        for path in POSTS:
            assert_error(c.post(path, json=body_for(path, "hi")), 503, "model_unavailable")


def test_unexpected_error_is_hidden(monkeypatch, caplog):
    with TestClient(without_accounts(create_app(Settings())), base_url=LOCAL) as c:
        def fail(text):
            raise RuntimeError(f"secret detail: {text}")
        monkeypatch.setattr(c.app.state.service, "predict", fail)
        with caplog.at_level(logging.DEBUG):
            r = c.post("/api/predict", json={"text": "secretword"})
            assert_error(r, 500, "internal_error")
            assert c.get("/api/health").status_code == 503
        assert "secret" not in r.text and "RuntimeError" in caplog.text and "secret" not in caplog.text


def test_cors_is_off_unless_configured(client):
    origin = "http://localhost:5173"
    assert "access-control-allow-origin" not in client.get("/api/health", headers={"Origin": origin}).headers
    with TestClient(create_app(Settings(allowed_origins=(origin,))), base_url=LOCAL) as c:
        ok = c.get("/api/health", headers={"Origin": origin})
        assert ok.headers["access-control-allow-origin"] == origin
        assert "access-control-allow-origin" not in c.get("/api/health", headers={"Origin": "http://evil.test"}).headers


def test_settings_from_environment(monkeypatch):
    monkeypatch.setenv("EMOTIS_MARGIN_THRESHOLD", "0.9")
    monkeypatch.setenv("EMOTIS_ALLOWED_ORIGINS", "http://a.test, http://b.test")
    assert Settings.from_env().allowed_hosts == Settings.allowed_hosts
    monkeypatch.setenv("EMOTIS_ALLOWED_HOSTS", "Emotis.test, ")
    s = Settings.from_env()
    assert (s.margin_threshold, s.allowed_origins) == (0.9, ("http://a.test", "http://b.test"))
    assert s.allowed_hosts == ("emotis.test",)


def test_documentation(client):
    assert client.get("/docs").status_code == 200
    spec = client.get("/openapi.json").json()
    assert set(spec["paths"]) == {"/api/predict", "/api/batch-predict", "/api/explain", "/api/health",
                                  "/api/auth/signup", "/api/auth/login", "/api/auth/logout", "/api/auth/me",
                                  "/api/history", "/api/history/files", "/api/history/import",
                                  "/api/history/messages/{item_id}", "/api/history/files/{item_id}"}
    for path in POSTS:
        schema = spec["paths"][path]["post"]["responses"]["422"]["content"]["application/json"]["schema"]
        assert schema["$ref"].endswith("/ErrorResponse")
