"""Response cache used by the providers."""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Mapping
from typing import Any, Protocol, runtime_checkable

from redis.asyncio import Redis
from redis.exceptions import RedisError

from research_panel.core.logging import get_logger
from research_panel.providers.redaction import is_sensitive

logger = get_logger(__name__)


@runtime_checkable
class Cache(Protocol):
    """Minimal async cache contract."""

    async def get(self, key: str) -> str | None: ...

    async def set(self, key: str, value: str, ttl: int) -> None: ...

    async def close(self) -> None: ...


class NullCache:
    """Cache that stores nothing."""

    async def get(self, key: str) -> str | None:
        return None

    async def set(self, key: str, value: str, ttl: int) -> None:
        return None

    async def close(self) -> None:
        return None


class MemoryCache:
    """In-process cache with time based expiry."""

    def __init__(self) -> None:
        self._store: dict[str, tuple[float, str]] = {}

    async def get(self, key: str) -> str | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if expires_at <= time.monotonic():
            self._store.pop(key, None)
            return None
        return value

    async def set(self, key: str, value: str, ttl: float) -> None:
        if ttl <= 0:
            return None
        self._store[key] = (time.monotonic() + ttl, value)
        return None

    async def close(self) -> None:
        return None


class RedisCache:
    """Redis-backed cache that degrades to no caching when Redis is down."""

    def __init__(self, url: str, *, client: Redis | None = None) -> None:
        self._client = client or Redis.from_url(url, decode_responses=True)
        self._available = True

    async def get(self, key: str) -> str | None:
        if not self._available:
            return None
        try:
            value = await self._client.get(key)
        except RedisError as error:
            self._degrade(error)
            return None
        if value is None:
            return None
        return str(value)

    async def set(self, key: str, value: str, ttl: int) -> None:
        if not self._available or ttl <= 0:
            return
        try:
            await self._client.set(key, value, ex=ttl)
        except RedisError as error:
            self._degrade(error)

    async def close(self) -> None:
        try:
            await self._client.aclose()
        except RedisError:
            return

    def _degrade(self, error: Exception) -> None:
        self._available = False
        logger.warning("Redis cache is unavailable, continuing without cache: %s", error)


def build_cache_key(provider: str, endpoint: str, params: Mapping[str, Any]) -> str:
    """Build a stable cache key without credentials."""
    public = {name: value for name, value in params.items() if not is_sensitive(name)}
    serialized = json.dumps(
        {
            "provider": provider,
            "endpoint": endpoint,
            "params": {name: public[name] for name in sorted(public)},
        },
        ensure_ascii=False,
        default=str,
        separators=(",", ":"),
    )
    return f"provider-cache:{hashlib.sha256(serialized.encode('utf-8')).hexdigest()}"
