"""Redis-backed auth rate limiter with automatic in-memory sliding-window fallback."""

import asyncio
import secrets
import time
from collections import deque
from typing import Any, cast

from fastapi import Request, status

from app.core.config import get_settings
from app.core.exceptions import AppError

try:
    import redis.asyncio as aioredis
except ImportError:  # pragma: no cover
    aioredis = None  # type: ignore[assignment]

_MAX_BUCKETS_BEFORE_SWEEP = 512

_SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local now_ms = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local member = ARGV[4]
local cutoff_ms = now_ms - window_ms

redis.call("ZREMRANGEBYSCORE", key, "-inf", cutoff_ms)
local count = tonumber(redis.call("ZCARD", key))
if count >= limit then
    local oldest = redis.call("ZRANGE", key, 0, 0, "WITHSCORES")
    local oldest_ms = now_ms
    if oldest and #oldest >= 2 then
        oldest_ms = tonumber(oldest[2])
    end
    local remaining_ms = math.max(1000, window_ms - (now_ms - oldest_ms))
    if tonumber(redis.call("PTTL", key)) < 0 then
        redis.call("PEXPIRE", key, remaining_ms)
    end
    local retry_after = math.max(1, math.floor((window_ms - (now_ms - oldest_ms)) / 1000) + 1)
    return {0, retry_after}
end

redis.call("ZADD", key, now_ms, member)
redis.call("PEXPIRE", key, window_ms)
return {1, 0}
"""


class AuthRateLimiter:
    """Sliding-window rate limiter keyed by endpoint bucket and client address."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = {}
        self._lock = asyncio.Lock()
        self._last_sweep: float = 0.0

    def _evict_idle_buckets(self, cutoff: float, now: float, window: int) -> None:
        if now - self._last_sweep < window and len(self._buckets) < _MAX_BUCKETS_BEFORE_SWEEP:
            return
        self._last_sweep = now
        stale_keys = [
            bucket_key
            for bucket_key, dq in self._buckets.items()
            if not dq or dq[-1] <= cutoff
        ]
        for bucket_key in stale_keys:
            del self._buckets[bucket_key]

    async def check(self, request: Request, *, bucket: str) -> None:
        """Raise 429 AppError if the caller exceeds the configured sliding window limit."""
        settings = get_settings()
        limit = settings.AUTH_RATE_LIMIT_MAX_ATTEMPTS
        window = settings.AUTH_RATE_LIMIT_WINDOW_SECONDS
        client_host = request.client.host if request.client else "unknown"
        key = f"rl:{bucket}:{client_host}"

        # Try Redis in production/docker environments, fallback cleanly if offline
        if settings.ENVIRONMENT == "production" and aioredis is not None:
            redis_result = await self._check_redis(settings.REDIS_URL, key, limit, window)
            if redis_result is not None:
                allowed, retry_after = redis_result
                if not allowed:
                    raise AppError(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        message="Too many authentication attempts. Please retry later.",
                        headers={"Retry-After": str(retry_after)},
                    )
                return

        now = time.monotonic()
        cutoff = now - window
        async with self._lock:
            self._evict_idle_buckets(cutoff, now, window)
            dq = self._buckets.get(key)
            if dq is None:
                dq = deque()
                self._buckets[key] = dq
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                retry_after = max(1, int(window - (now - dq[0])) + 1)
                raise AppError(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    message="Too many authentication attempts. Please retry later.",
                    headers={"Retry-After": str(retry_after)},
                )
            dq.append(now)

    async def _check_redis(
        self, redis_url: str, key: str, limit: int, window: int
    ) -> tuple[bool, int] | None:
        client = None
        try:
            client = aioredis.from_url(redis_url, socket_connect_timeout=0.3, socket_timeout=0.3)
            now_ms = int(time.time() * 1000)
            window_ms = max(1, window * 1000)
            member = f"{now_ms}:{secrets.token_hex(6)}"
            eval_coro = cast(
                Any,
                client.eval(
                    _SLIDING_WINDOW_LUA,
                    1,
                    key,
                    str(now_ms),
                    str(window_ms),
                    str(limit),
                    member,
                ),
            )
            raw = await eval_coro
            allowed = bool(int(raw[0]))
            retry_after = int(raw[1])
            return allowed, retry_after if not allowed else 0
        except Exception:
            return None
        finally:
            if client is not None:
                await client.aclose()

    def reset(self) -> None:
        """Clear in-memory rate-limit counters (intended for isolated unit tests)."""
        self._buckets.clear()
        self._last_sweep = 0.0


auth_rate_limiter = AuthRateLimiter()


def rate_limit_dependency(bucket: str):
    """Build a FastAPI dependency enforcing auth rate limits for ``bucket``."""

    async def _limit(request: Request) -> None:
        await auth_rate_limiter.check(request, bucket=bucket)

    return _limit
