"""Rate limits for live demo runs.

Owner-key runs (a valid demo access key): 5 runs per IP per hour
(DEMO_RATE_PER_HOUR) and 40 runs per day across every visitor (DEMO_DAILY_CAP).

Bring-your-own-key runs: 20 per IP per hour (DEMO_BYOK_RATE_PER_HOUR) and no
shared daily cap, because those calls are billed to the visitor.

When UPSTASH_REDIS_REST_URL and UPSTASH_REDIS_REST_TOKEN are both set, the
counters live in Upstash Redis so every serverless instance shares them.
Otherwise the counters are in memory on this process. On Vercel that memory
is not shared: each warm instance has its own counts, so the real ceiling
can be higher than the configured cap while several instances are up. A
tight loop against one instance still stops. There is no second paid
service in the default path.

If Redis is configured but the call fails, this falls back to the in-memory
counters and logs the failure type. The token is never logged.
"""
import logging
import os
import time
from collections import defaultdict, deque
from threading import Lock

import httpx

log = logging.getLogger(__name__)

HOUR_SECONDS = 3600

_hits: dict[str, deque] = defaultdict(deque)
_byok_hits: dict[str, deque] = defaultdict(deque)
_daily_total = [0]
_day_stamp = [None]
_lock = Lock()


class RateLimited(Exception):
    def __init__(self, retry_after: int, scope: str, message: str):
        self.retry_after = max(1, int(retry_after))
        self.scope = scope
        super().__init__(message)


def reset() -> None:
    """Clear in-memory counters. Tests use this; production does not."""
    with _lock:
        _hits.clear()
        _byok_hits.clear()
        _daily_total[0] = 0
        _day_stamp[0] = None


def _positive_int(name: str, default: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        value = default
    return max(1, value)


def limits() -> tuple[int, int]:
    return _positive_int("DEMO_RATE_PER_HOUR", 5), _positive_int("DEMO_DAILY_CAP", 40)


def byok_limit() -> int:
    return _positive_int("DEMO_BYOK_RATE_PER_HOUR", 20)


def _byok_message(per_hour: int) -> str:
    return (
        f"Too many own-key runs from this network in the last hour "
        f"(limit {per_hour} per hour). Sample results stay available. Try again later."
    )


def _message(scope: str, per_hour: int, daily_cap: int) -> str:
    if scope == "daily":
        return (
            f"This demo has reached its daily cap of {daily_cap} live runs. "
            "Sample results stay available, and the cap resets tomorrow."
        )
    return (
        f"Too many live runs from this network in the last hour "
        f"(limit {per_hour} per hour, {daily_cap} per day for everyone). "
        "Sample results stay available. Try again later."
    )


def _seconds_until_next_hour() -> int:
    now = time.gmtime()
    return max(1, (60 - now.tm_min - 1) * 60 + (60 - now.tm_sec))


def _seconds_until_utc_midnight() -> int:
    now = time.gmtime()
    return max(1, (24 - now.tm_hour - 1) * 3600 + (60 - now.tm_min - 1) * 60 + (60 - now.tm_sec))


def _redis_config() -> tuple[str, str] | None:
    url = os.getenv("UPSTASH_REDIS_REST_URL", "").strip().rstrip("/")
    token = os.getenv("UPSTASH_REDIS_REST_TOKEN", "").strip()
    if url and token:
        return url, token
    return None


def _check_redis(client_id: str, per_hour: int, daily_cap: int) -> None:
    url, token = _redis_config() or ("", "")
    hour_bucket = time.strftime("%Y%m%d%H", time.gmtime())
    day_bucket = time.strftime("%Y%m%d", time.gmtime())
    ip_key = f"ara:hour:{client_id}:{hour_bucket}"
    day_key = f"ara:day:{day_bucket}"
    resp = httpx.post(
        f"{url}/pipeline",
        headers={"Authorization": f"Bearer {token}"},
        json=[
            ["INCR", ip_key],
            ["EXPIRE", ip_key, HOUR_SECONDS * 2],
            ["INCR", day_key],
            ["EXPIRE", day_key, HOUR_SECONDS * 48],
        ],
        timeout=4.0,
    )
    resp.raise_for_status()
    data = resp.json()
    hour_count = int(data[0]["result"])
    day_count = int(data[2]["result"])
    if day_count > daily_cap:
        raise RateLimited(_seconds_until_utc_midnight(), "daily", _message("daily", per_hour, daily_cap))
    if hour_count > per_hour:
        raise RateLimited(_seconds_until_next_hour(), "hourly", _message("hourly", per_hour, daily_cap))


def _check_memory(client_id: str, per_hour: int, daily_cap: int) -> None:
    now = time.time()
    today = time.strftime("%Y-%m-%d", time.gmtime())
    with _lock:
        if _day_stamp[0] != today:
            _day_stamp[0] = today
            _daily_total[0] = 0
            _hits.clear()
        window = _hits[client_id]
        while window and now - window[0] > HOUR_SECONDS:
            window.popleft()
        if _daily_total[0] >= daily_cap:
            raise RateLimited(
                _seconds_until_utc_midnight(), "daily", _message("daily", per_hour, daily_cap)
            )
        if len(window) >= per_hour:
            retry = int(HOUR_SECONDS - (now - window[0])) + 1
            raise RateLimited(max(retry, 1), "hourly", _message("hourly", per_hour, daily_cap))
        window.append(now)
        _daily_total[0] += 1


def _check_redis_byok(client_id: str, per_hour: int) -> None:
    url, token = _redis_config() or ("", "")
    hour_bucket = time.strftime("%Y%m%d%H", time.gmtime())
    ip_key = f"ara:byok:hour:{client_id}:{hour_bucket}"
    resp = httpx.post(
        f"{url}/pipeline",
        headers={"Authorization": f"Bearer {token}"},
        json=[
            ["INCR", ip_key],
            ["EXPIRE", ip_key, HOUR_SECONDS * 2],
        ],
        timeout=4.0,
    )
    resp.raise_for_status()
    hour_count = int(resp.json()[0]["result"])
    if hour_count > per_hour:
        raise RateLimited(_seconds_until_next_hour(), "hourly", _byok_message(per_hour))


def _check_memory_byok(client_id: str, per_hour: int) -> None:
    now = time.time()
    with _lock:
        window = _byok_hits[client_id]
        while window and now - window[0] > HOUR_SECONDS:
            window.popleft()
        if len(window) >= per_hour:
            retry = int(HOUR_SECONDS - (now - window[0])) + 1
            raise RateLimited(max(retry, 1), "hourly", _byok_message(per_hour))
        window.append(now)


def check(client_id: str, *, byok: bool = False) -> None:
    """Raise RateLimited when this caller, or the whole demo, is over the cap.

    Own-key runs use a separate hourly counter and do not consume the shared
    daily cap that protects the owner's credits.
    """
    if byok:
        per_hour = byok_limit()
        if _redis_config():
            try:
                _check_redis_byok(client_id, per_hour)
                return
            except RateLimited:
                raise
            except Exception as exc:
                log.warning(
                    "Upstash rate limit unavailable (%s); using in-memory counters",
                    type(exc).__name__,
                )
        _check_memory_byok(client_id, per_hour)
        return
    per_hour, daily_cap = limits()
    if _redis_config():
        try:
            _check_redis(client_id, per_hour, daily_cap)
            return
        except RateLimited:
            raise
        except Exception as exc:
            log.warning("Upstash rate limit unavailable (%s); using in-memory counters", type(exc).__name__)
    _check_memory(client_id, per_hour, daily_cap)


def client_id_from(request) -> str:
    """Prefer the platform client IP, then the first forwarded address."""
    real = (request.headers.get("x-real-ip") or "").strip()
    if real:
        return real[:80]
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()[:80] or "unknown"
    host = getattr(getattr(request, "client", None), "host", "") or ""
    return host[:80] or "unknown"
