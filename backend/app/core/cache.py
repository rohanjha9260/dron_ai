"""Redis-backed JSON cache with graceful in-memory TTL fallback."""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from redis.asyncio import Redis

from app.core.config import get_settings

logger = logging.getLogger("dron_ai.cache")


class CacheClient:
    """Async JSON cache backed by Redis with an in-memory TTL fallback."""

    def __init__(self, redis_url: str | None = None, *, max_memory_entries: int = 1024) -> None:
        settings = get_settings()
        self.redis_url = redis_url or settings.REDIS_URL
        self.max_memory_entries = max(1, max_memory_entries)
        self._redis: Redis | None = None
        self._memory: dict[str, tuple[float, str]] = {}

    def _prune_memory(self) -> None:
        now = time.monotonic()
        expired = [k for k, (exp, _) in self._memory.items() if now > exp]
        for k in expired:
            self._memory.pop(k, None)
        if len(self._memory) >= self.max_memory_entries:
            overflow = len(self._memory) - self.max_memory_entries + 1
            for k in list(self._memory.keys())[:overflow]:
                self._memory.pop(k, None)

    def _get_redis(self) -> Redis:
        if self._redis is None:
            self._redis = Redis.from_url(
                self.redis_url,
                decode_responses=True,
                socket_connect_timeout=0.5,
                socket_timeout=0.5,
            )
        return self._redis

    async def get_json(self, key: str) -> dict[str, Any] | None:
        """Fetch a cached JSON dict if present and unexpired."""
        try:
            raw = await self._get_redis().get(key)
            if isinstance(raw, str):
                parsed = json.loads(raw)
                return parsed if isinstance(parsed, dict) else None
        except Exception:
            pass

        entry = self._memory.get(key)
        if entry is None:
            return None
        expires_at, raw = entry
        if time.monotonic() > expires_at:
            self._memory.pop(key, None)
            return None
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None

    async def set_json(self, key: str, value: dict[str, Any], ttl_seconds: int = 300) -> None:
        """Store a JSON dict with TTL in Redis, falling back to local memory on Redis errors."""
        serialized = json.dumps(value, default=str)
        ttl = max(1, ttl_seconds)
        try:
            await self._get_redis().setex(key, ttl, serialized)
            self._memory.pop(key, None)
        except Exception as exc:
            self._prune_memory()
            self._memory[key] = (time.monotonic() + ttl, serialized)
            logger.debug("Redis cache set failed for %s, kept in-memory fallback: %s", key, exc)

    async def delete(self, key: str) -> None:
        """Invalidate a cache key from both Redis and memory fallback."""
        self._memory.pop(key, None)
        try:
            await self._get_redis().delete(key)
        except Exception:
            pass

    async def close(self) -> None:
        """Close underlying Redis client if initialized."""
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None


_cache_singleton: CacheClient | None = None


def get_cache_client() -> CacheClient:
    """Return process-wide CacheClient singleton."""
    global _cache_singleton
    if _cache_singleton is None:
        _cache_singleton = CacheClient()
    return _cache_singleton
