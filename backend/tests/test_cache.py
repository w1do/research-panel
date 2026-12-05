"""Cache implementations."""

from __future__ import annotations

import asyncio

from redis.asyncio import Redis

from research_panel.providers.cache import MemoryCache, NullCache, RedisCache
from tests.conftest import TEST_REDIS_URL, requires_redis


async def test_memory_cache_stores_values() -> None:
    cache = MemoryCache()
    await cache.set("key", "value", ttl=60)

    assert await cache.get("key") == "value"
    assert await cache.get("missing") is None


async def test_memory_cache_expires_values() -> None:
    cache = MemoryCache()
    await cache.set("key", "value", ttl=0.01)
    await asyncio.sleep(0.02)

    assert await cache.get("key") is None


async def test_memory_cache_ignores_zero_ttl() -> None:
    cache = MemoryCache()
    await cache.set("key", "value", ttl=0)

    assert await cache.get("key") is None


async def test_null_cache_stores_nothing() -> None:
    cache = NullCache()
    await cache.set("key", "value", ttl=60)

    assert await cache.get("key") is None


@requires_redis
async def test_redis_cache_roundtrip() -> None:
    cache = RedisCache(TEST_REDIS_URL)
    try:
        await cache.set("research-panel:test", "value", ttl=30)
        assert await cache.get("research-panel:test") == "value"
    finally:
        await cache.close()


async def test_redis_cache_degrades_when_unavailable() -> None:
    client = Redis.from_url("redis://127.0.0.1:1/0", socket_connect_timeout=0.1)
    cache = RedisCache(TEST_REDIS_URL, client=client)
    try:
        assert await cache.get("research-panel:missing") is None
        await cache.set("research-panel:missing", "value", ttl=30)
        assert await cache.get("research-panel:missing") is None
    finally:
        await cache.close()
