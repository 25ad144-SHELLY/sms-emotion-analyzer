from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app
from backend.app.ratelimit import WINDOW_SECONDS, RateLimiter, client_key, parse_ip
from helpers import without_accounts

LOCAL = "http://127.0.0.1"
ORIGIN = "https://site.test"


class Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(RateLimiter.__init__, "__defaults__", (*RateLimiter.__init__.__defaults__[:-1], clock))
    return clock


def serve(ip="203.0.113.1", **settings):
    settings = {"rate_limit": 3, "batch_rate_limit": 2} | settings
    return TestClient(without_accounts(create_app(Settings(**settings))), base_url=LOCAL, client=(ip, 5000))


def predict(client, **headers):
    return client.post("/api/predict", json={"text": "I am happy"}, headers=headers)


def scope(*forwarded, client=("198.51.100.7", 1)):
    return {"client": client, "headers": [(b"x-forwarded-for", f.encode("latin-1")) for f in forwarded]}


# The limiter

def test_allows_the_limit_then_says_how_long_to_wait():
    clock = Clock()
    limiter = RateLimiter(2, clock=clock)
    assert limiter.wait("a") == 0
    clock.now += 20
    assert limiter.wait("a") == 0
    assert limiter.wait("a") == WINDOW_SECONDS - 20
    assert limiter.wait("b") == 0


def test_waiting_as_long_as_told_is_enough_and_the_window_slides():
    clock = Clock()
    limiter = RateLimiter(2, clock=clock)
    limiter.wait("a")
    clock.now += 30.5
    limiter.wait("a")
    for _ in range(50):  # refused requests do not make the wait longer
        seconds = limiter.wait("a")
    assert seconds == 30
    clock.now += seconds
    assert limiter.wait("a") == 0
    assert limiter.wait("a") > 0  # only the first request had expired


def test_quiet_clients_are_forgotten():
    clock = Clock()
    limiter = RateLimiter(5, clock=clock)
    for i in range(100):
        limiter.wait(str(i))
    assert limiter.clients == 100
    clock.now += WINDOW_SECONDS
    limiter.wait("new")
    assert limiter.clients == 1


def test_memory_cap_forgets_the_quietest_client_first():
    clock = Clock()
    limiter = RateLimiter(1, max_clients=3, clock=clock)
    for name in "abc":
        clock.now += 1
        limiter.wait(name)
    for i in range(1000):
        if i == 0:
            assert limiter.wait("new") == 0
            assert limiter.wait("c") > 0  # still remembered
            assert limiter.wait("a") == 0  # was forgotten
        limiter.wait(f"flood {i}")
        assert limiter.clients <= 3


def test_counting_is_atomic():
    limiter = RateLimiter(100)
    with ThreadPoolExecutor(16) as pool:
        results = list(pool.map(lambda _: limiter.wait("a"), range(2000)))
    assert results.count(0) == 100


# Whose request it is

@pytest.mark.parametrize("text, ip", [
    ("203.0.113.9", "203.0.113.9"), (" 203.0.113.9 ", "203.0.113.9"), ("203.0.113.9:443", "203.0.113.9"),
    ("2001:db8::1", "2001:db8::1"), ("[2001:db8::1]", "2001:db8::1"), ("[2001:db8::1]:443", "2001:db8::1"),
    ("::ffff:203.0.113.9", "203.0.113.9"),
    *[(bad, "None") for bad in ("", "unknown", "_hidden", "203.0.113", "203.0.113.999", "1.2.3.4:x", "[2001:db8::1", "[::1]x",
                                "12345", "<script>", "1.2.3.4 5.6.7.8", "²")],
])
def test_reading_addresses(text, ip):
    assert str(parse_ip(text)) == ip


@pytest.mark.parametrize("trusted, forwarded, key", [
    (0, ["203.0.113.9"], "198.51.100.7"),
    (1, ["203.0.113.9"], "203.0.113.9"),
    (1, ["6.6.6.6, 203.0.113.9"], "203.0.113.9"),
    (2, ["6.6.6.6, 203.0.113.9, 10.0.0.1"], "203.0.113.9"),
    (2, ["6.6.6.6, 203.0.113.9", "10.0.0.1"], "203.0.113.9"),  # the header sent twice
    (1, ["not an address, 203.0.113.9"], "203.0.113.9"),
    # Missing, too short or malformed: the connection address
    (1, [], "198.51.100.7"), (1, [""], "198.51.100.7"), (2, ["203.0.113.9"], "198.51.100.7"),
    (1, ["203.0.113.9, unknown"], "198.51.100.7"), (2, ["203.0.113.9, unknown"], "198.51.100.7"),
    (2, ["203.0.113.9,"], "198.51.100.7"), (1, ["\xff\xfe"], "198.51.100.7"),
])
def test_only_entries_added_by_trusted_proxies_count(trusted, forwarded, key):
    assert client_key(scope(*forwarded), trusted) == key


def test_ipv6_counts_per_network():
    keys = [client_key(scope(ip), 1) for ip in ("2001:db8:1:2::1", "2001:db8:1:2:ffff::9", "2001:db8:1:3::1")]
    assert keys == ["2001:db8:1:2::/64"] * 2 + ["2001:db8:1:3::/64"]
    assert client_key(scope(client=("::1", 1)), 0) == "::/64"


def test_a_connection_without_an_address_still_counts():
    assert client_key(scope(client=None), 0) == "unknown"
    assert client_key(scope(client=("testclient", 1)), 0) == "testclient"


# The API

def test_limit_error_and_reset(clock):
    with serve() as c:
        assert [predict(c).status_code for _ in range(3)] == [200] * 3
        clock.now += 36
        r = predict(c)
        assert r.status_code == 429 and r.headers["retry-after"] == "24"
        assert r.json() == {"error": {"code": "rate_limited", "message": "Too many requests. Try again in 24 seconds."}}
        clock.now += 24
        assert predict(c).status_code == 200


def test_predict_and_explain_share_a_limit_and_batch_has_its_own():
    with serve() as c:
        predict(c)
        for _ in range(2):
            assert c.post("/api/explain", json={"text": "hi"}).status_code == 200
        assert predict(c).status_code == c.post("/api/explain", json={"text": "hi"}).status_code == 429
        assert [c.post("/api/batch-predict", json={"texts": ["hi"]}).status_code for _ in range(3)] == [200, 200, 429]
        assert all(c.get("/api/health").status_code == 200 for _ in range(20))


def test_invalid_requests_count():
    with serve() as c:
        assert [c.post("/api/predict", json={"text": ""}).status_code for _ in range(4)] == [422, 422, 422, 429]


def test_made_up_addresses_do_not_help():
    with serve() as c:  # the default: the header is ignored
        assert [predict(c, **{"X-Forwarded-For": f"6.6.6.{i}"}).status_code for i in range(4)] == [200] * 3 + [429]
    with serve(trusted_proxies=1) as c:  # the proxy adds the real address on the right
        codes = [predict(c, **{"X-Forwarded-For": f"6.6.6.{i}, 203.0.113.9"}).status_code for i in range(4)]
        assert codes == [200] * 3 + [429]
        assert predict(c, **{"X-Forwarded-For": "6.6.6.6, 203.0.113.10"}).status_code == 200


def test_simultaneous_requests():
    with serve(rate_limit=10) as c, ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: predict(c).status_code, range(40)))
    assert (codes.count(200), codes.count(429)) == (10, 30)


def test_cors_preflight_is_free_and_errors_can_be_read_by_the_website():
    ask = {"Origin": ORIGIN, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"}
    with serve(allowed_origins=(ORIGIN,)) as c:
        for _ in range(20):
            assert c.options("/api/predict", headers=ask).status_code == 200
        assert [predict(c, Origin=ORIGIN).status_code for _ in range(3)] == [200] * 3
        r = predict(c, Origin=ORIGIN)
        assert r.status_code == 429 and r.headers["access-control-allow-origin"] == ORIGIN
        assert "Retry-After" in r.headers["access-control-expose-headers"]
        assert c.options("/api/predict", headers=ask).status_code == 200
        assert "access-control-allow-origin" not in predict(c, Origin="https://evil.test").headers


def test_options_without_cors_are_not_counted():
    with serve() as c:
        for _ in range(20):
            assert c.options("/api/predict").status_code == 405
        assert predict(c).status_code == 200


def test_the_body_is_not_read_after_the_limit():
    with serve(rate_limit=1) as c:
        predict(c)
        # Too large a body would give 413 if it had been looked at.
        assert c.post("/api/predict", content=b"x" * 3_000_000).status_code == 429


def test_nothing_about_the_client_is_logged(caplog):
    with serve(trusted_proxies=1) as c, caplog.at_level(logging.DEBUG):
        for _ in range(5):
            c.post("/api/predict", json={"text": "secretword"}, headers={"X-Forwarded-For": "203.0.113.77"})
    ours = [r.getMessage() for r in caplog.records if r.name.startswith(("emotis", "backend"))]
    assert "secretword" not in caplog.text and "203.0.113.77" not in " ".join(ours)


def test_limits_can_be_turned_off():
    with serve(rate_limit=0, batch_rate_limit=0) as c:
        assert {predict(c).status_code for _ in range(10)} == {200}


def test_settings(monkeypatch):
    s = Settings.from_env()
    assert (s.rate_limit, s.batch_rate_limit, s.trusted_proxies) == (60, 10, 0)
    for name, value in (("RATE_LIMIT", "5"), ("BATCH_RATE_LIMIT", "0"), ("TRUSTED_PROXIES", "2")):
        monkeypatch.setenv(f"EMOTIS_{name}", value)
    s = Settings.from_env()
    assert (s.rate_limit, s.batch_rate_limit, s.trusted_proxies) == (5, 0, 2)
    with pytest.raises(ValueError):
        Settings(trusted_proxies=-1)


def test_the_limit_is_documented(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert all("429" in paths[p]["post"]["responses"] for p in ("/api/predict", "/api/explain", "/api/batch-predict"))
