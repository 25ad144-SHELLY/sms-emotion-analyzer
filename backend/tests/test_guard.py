from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from backend.app.config import MAX_BATCH, MAX_TEXT_CHARS, Settings
from backend.app.guard import MAX_BODY_BYTES, host_name
from backend.app.main import create_app


@pytest.mark.parametrize("host", ["127.0.0.1", "127.0.0.1:8000", "localhost:8000", "LOCALHOST"])
def test_local_hosts_are_accepted(client, host):
    assert client.get("/api/health", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize("host", ["evil.example", "evil.example:8000", "localhost.evil.example", "127.0.0.1.evil.example", ""])
def test_other_hosts_are_refused(client, host):
    r = client.post("/api/predict", json={"text": "hi"}, headers={"Host": host})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_host"


def test_more_hosts_can_be_allowed():
    with TestClient(create_app(Settings(allowed_hosts=("emotis.test",))), base_url="http://emotis.test") as c:
        assert c.get("/api/health").status_code == 200
        assert c.get("/api/health", headers={"Host": "127.0.0.1"}).status_code == 400


def test_ports_and_ipv6():
    assert [host_name(h) for h in ("a:1", "a", "[::1]:8000", "[::1]")] == ["a", "a", "[::1]", "[::1]"]


def test_the_largest_valid_batch_still_fits(client):
    body = json.dumps({"texts": ["😭" * MAX_TEXT_CHARS] * MAX_BATCH}, indent=1)
    assert MAX_BODY_BYTES * 0.99 < len(body) <= MAX_BODY_BYTES
    r = client.post("/api/batch-predict", content=body, headers={"Content-Type": "application/json"})
    assert r.status_code == 200 and r.json()["count"] == MAX_BATCH


@pytest.mark.parametrize("streamed", [False, True])
def test_larger_bodies_are_refused(client, streamed):
    body = b"x" * (MAX_BODY_BYTES + 1)
    # A generator is sent in chunks without a Content-Length header.
    content = (body[i:i + 65536] for i in range(0, len(body), 65536)) if streamed else body
    r = client.post("/api/predict", content=content, headers={"Content-Type": "application/json"})
    assert r.status_code == 413 and r.json()["error"]["code"] == "too_large"
