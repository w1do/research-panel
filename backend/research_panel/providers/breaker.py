"""Cooldown of providers after fatal failures (bad key, quota, spend limit).

The cooldown is stored in the shared Redis cache used by the providers, so a
broken key does not cost a full run of failed requests every time. When Redis
is unavailable the cache degrades to no-op reads and the breaker is simply off.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from research_panel.core.config import Settings
from research_panel.core.exceptions import SpendLimitExceeded
from research_panel.core.logging import get_logger
from research_panel.providers.base import ProviderError, ProviderKind
from research_panel.providers.cache import Cache, RedisCache

logger = get_logger(__name__)

COOLDOWN_KEY_PREFIX = "provider-cooldown:"
CODE_COOLDOWN = "cooldown"
CODE_AUTH = "auth_failed"
CODE_QUOTA = "quota_exceeded"
CODE_SPEND_LIMIT = "spend_limit"
AUTH_COOLDOWN_SECONDS = 6 * 3600
SPEND_COOLDOWN_MAX_SECONDS = 32 * 24 * 3600
BLOCKING_KINDS = frozenset({ProviderKind.AUTH, ProviderKind.QUOTA})


class CooldownActive(Exception):
    """Provider call was skipped because the provider is on cooldown."""

    code = CODE_COOLDOWN

    def __init__(self, source: str, message: str) -> None:
        super().__init__(message)
        self.source = source
        self.message = message


@dataclass(frozen=True, slots=True)
class CooldownState:
    """Active cooldown of one provider."""

    source: str
    code: str
    message: str
    until: datetime

    def payload(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "code": self.code,
            "message": self.message,
            "until": self.until.isoformat(),
        }


class ProviderCooldown:
    """Marks a provider as paused and reports it while the pause is active."""

    def __init__(self, cache: Cache) -> None:
        self._cache = cache

    async def active(self, source: str) -> CooldownState | None:
        """Return the active cooldown of the provider, if there is one."""
        raw = await self._cache.get(_key(source))
        state = _parse(raw, source)
        if state is None or state.until <= datetime.now(tz=UTC):
            return None
        return state

    async def trip(self, source: str, code: str, message: str, *, ttl: int) -> None:
        """Pause the provider until ``ttl`` seconds pass or someone resets it."""
        until = datetime.now(tz=UTC) + timedelta(seconds=ttl)
        payload = CooldownState(source=source, code=code, message=message, until=until).payload()
        await self._cache.set(_key(source), json.dumps(payload, ensure_ascii=False), ttl)
        logger.warning("provider %s paused for %ss: %s", source, ttl, message)

    async def reset(self, source: str) -> None:
        """Drop the cooldown after a successful check or a settings change."""
        expired = {"source": source, "until": datetime.now(tz=UTC).isoformat()}
        await self._cache.set(_key(source), json.dumps(expired, ensure_ascii=False), 1)

    async def aclose(self) -> None:
        await self._cache.close()


def cooldown_seconds(error: BaseException) -> int | None:
    """Return the cooldown for a fatal provider failure; ``None`` if it is not fatal."""
    if isinstance(error, SpendLimitExceeded):
        return _seconds_until_next_month()
    if isinstance(error, ProviderError) and error.kind in BLOCKING_KINDS:
        return AUTH_COOLDOWN_SECONDS
    return None


def cooldown_code(error: BaseException) -> str:
    """Public code of the failure that paused the provider."""
    if isinstance(error, SpendLimitExceeded):
        return CODE_SPEND_LIMIT
    if isinstance(error, ProviderError) and error.kind is ProviderKind.QUOTA:
        return CODE_QUOTA
    return CODE_AUTH


def build_provider_cooldown(settings: Settings) -> ProviderCooldown:
    """Build the shared cooldown backed by the providers' Redis cache."""
    return ProviderCooldown(RedisCache(settings.redis_url))


def _key(source: str) -> str:
    return f"{COOLDOWN_KEY_PREFIX}{source}"


def _parse(raw: str | None, source: str) -> CooldownState | None:
    if not raw:
        return None
    try:
        payload = json.loads(raw)
        until = datetime.fromisoformat(str(payload["until"]))
    except (KeyError, TypeError, ValueError):
        return None
    if until.tzinfo is None:
        until = until.replace(tzinfo=UTC)
    return CooldownState(
        source=str(payload.get("source") or source),
        code=str(payload.get("code") or CODE_COOLDOWN),
        message=str(payload.get("message") or "источник на паузе после ошибки"),
        until=until,
    )


def _seconds_until_next_month(now: datetime | None = None) -> int:
    current = now or datetime.now(tz=UTC)
    year, month = (current.year + 1, 1) if current.month == 12 else (current.year, current.month + 1)
    delta = (datetime(year, month, 1, tzinfo=UTC) - current).total_seconds()
    return int(min(max(delta, 60.0), SPEND_COOLDOWN_MAX_SECONDS))
