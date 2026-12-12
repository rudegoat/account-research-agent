import httpx
import pytest

from app import ratelimit
from app.ratelimit import RateLimited, check, client_id_from


def test_hourly_limit_is_per_ip(monkeypatch):
    monkeypatch.setenv("DEMO_RATE_PER_HOUR", "2")
    monkeypatch.setenv("DEMO_DAILY_CAP", "40")
    check("1.1.1.1")
    check("1.1.1.1")
    check("2.2.2.2")
    with pytest.raises(RateLimited) as exc:
        check("1.1.1.1")
    assert exc.value.scope == "hourly"
    assert exc.value.retry_after > 0
    assert "Sample results" in str(exc.value)


def test_hour_window_slides(monkeypatch):
    monkeypatch.setenv("DEMO_RATE_PER_HOUR", "1")
    monkeypatch.setenv("DEMO_DAILY_CAP", "40")
    check("1.2.3.4")
    ratelimit._hits["1.2.3.4"][0] -= 3601
    check("1.2.3.4")


def test_daily_cap_is_shared_across_visitors(monkeypatch):
    monkeypatch.setenv("DEMO_RATE_PER_HOUR", "10")
    monkeypatch.setenv("DEMO_DAILY_CAP", "2")
    check("1.1.1.1")
    check("2.2.2.2")
    with pytest.raises(RateLimited) as exc:
        check("3.3.3.3")
    assert exc.value.scope == "daily"
    assert "daily cap" in str(exc.value)


def test_client_id_prefers_real_ip_then_forwarded():
    class Both:
        headers = {"x-real-ip": "198.51.100.8", "x-forwarded-for": "203.0.113.9, 70.41.3.18"}
        client = type("C", (), {"host": "10.0.0.1"})()

    assert client_id_from(Both()) == "198.51.100.8"

    class Forwarded:
        headers = {"x-forwarded-for": "203.0.113.9, 70.41.3.18"}
        client = type("C", (), {"host": "10.0.0.1"})()

    assert client_id_from(Forwarded()) == "203.0.113.9"

    class Direct:
        headers: dict = {}
        client = type("C", (), {"host": "10.0.0.1"})()

    assert client_id_from(Direct()) == "10.0.0.1"


def test_upstash_daily_cap(monkeypatch):
    monkeypatch.setenv("UPSTASH_REDIS_REST_URL", "https://example.upstash.io")
    monkeypatch.setenv("UPSTASH_REDIS_REST_TOKEN", "test-token")
    monkeypatch.setenv("DEMO_RATE_PER_HOUR", "5")
    monkeypatch.setenv("DEMO_DAILY_CAP", "40")
    seen = {}

    class Resp:
        def raise_for_status(self):
            return None

        def json(self):
            return [{"result": 1}, {"result": 1}, {"result": 41}, {"result": 1}]

    def fake_post(url, headers=None, json=None, timeout=None):
        seen["url"] = url
        seen["headers"] = headers
        seen["json"] = json
        return Resp()

    monkeypatch.setattr(ratelimit.httpx, "post", fake_post)
    with pytest.raises(RateLimited) as exc:
        check("203.0.113.4")
    assert exc.value.scope == "daily"
    assert seen["url"].endswith("/pipeline")
    assert seen["headers"]["Authorization"] == "Bearer test-token"
    assert "test-token" not in str(exc.value)
    assert seen["json"][0][0] == "INCR"
    assert seen["json"][0][1].startswith("ara:hour:")
    assert seen["json"][2][0] == "INCR"
    assert seen["json"][2][1].startswith("ara:day:")


def test_upstash_outage_uses_memory(monkeypatch):
    monkeypatch.setenv("UPSTASH_REDIS_REST_URL", "https://example.upstash.io")
    monkeypatch.setenv("UPSTASH_REDIS_REST_TOKEN", "test-token")
    monkeypatch.setenv("DEMO_RATE_PER_HOUR", "1")
    monkeypatch.setenv("DEMO_DAILY_CAP", "40")

    def boom(*_args, **_kwargs):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(ratelimit.httpx, "post", boom)
    check("203.0.113.5")
    with pytest.raises(RateLimited) as exc:
        check("203.0.113.5")
    assert exc.value.scope == "hourly"
    assert "test-token" not in str(exc.value)


def test_byok_limit_is_separate_from_the_owner_cap(monkeypatch):
    monkeypatch.setenv("DEMO_RATE_PER_HOUR", "1")
    monkeypatch.setenv("DEMO_DAILY_CAP", "1")
    monkeypatch.setenv("DEMO_BYOK_RATE_PER_HOUR", "2")
    check("203.0.113.20")
    with pytest.raises(RateLimited):
        check("203.0.113.20")
    check("203.0.113.20", byok=True)
    check("203.0.113.20", byok=True)
    with pytest.raises(RateLimited) as exc:
        check("203.0.113.20", byok=True)
    assert exc.value.scope == "hourly"
    assert "own-key" in str(exc.value)
    assert "daily cap" not in str(exc.value)
