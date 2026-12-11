"""Provider factory building adapters from database service settings."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from research_panel.core.config import Settings
from research_panel.models.enums import ServiceName
from research_panel.providers.base import (
    CreditMeter,
    KeysProviderProtocol,
    LlmClientProtocol,
    PageFetcherProtocol,
    SemrushProviderProtocol,
    SerpProviderProtocol,
)
from research_panel.providers.breaker import ProviderCooldown
from research_panel.providers.cache import Cache, NullCache, RedisCache
from research_panel.providers.http import ConcurrencyLimiter, RateLimiter
from research_panel.providers.keysso import KeysSoProvider
from research_panel.providers.llm import DEFAULT_MODEL, LlmProvider
from research_panel.providers.page_meta import PageMetaProvider
from research_panel.providers.semrush import SemRushProvider
from research_panel.providers.serpapi import SerpApiProvider
from research_panel.services.service_config import ServiceConfig, ServiceConfigService
from research_panel.services.spend import SpendMeter

CheckProvider = SerpApiProvider | KeysSoProvider | SemRushProvider | LlmProvider


def build_check_provider(
    service: ServiceName,
    config: ServiceConfig,
    *,
    meter: CreditMeter | None = None,
    project_id: int | None = None,
) -> CheckProvider | None:
    """Build one provider for a connection check without caching or limits."""
    if not config.api_key:
        return None
    if service is ServiceName.SERPAPI:
        return SerpApiProvider(
            config.api_key,
            base_url=config.base_url,
            proxy_url=config.proxy_url,
            cache=NullCache(),
            use_cache=False,
            meter=meter,
            project_id=project_id,
        )
    if service is ServiceName.KEYSSO:
        return KeysSoProvider(
            config.api_key,
            base_url=config.base_url,
            proxy_url=config.proxy_url,
            cache=NullCache(),
            use_cache=False,
            meter=meter,
            project_id=project_id,
        )
    if service is ServiceName.SEMRUSH:
        return SemRushProvider(
            config.api_key,
            base_url=config.base_url,
            proxy_url=config.proxy_url,
            cache=NullCache(),
            use_cache=False,
            meter=meter,
            project_id=project_id,
        )
    return LlmProvider(
        config.api_key,
        base_url=config.base_url,
        model=config.model or DEFAULT_MODEL,
        proxy_url=config.proxy_url,
        meter=meter,
        project_id=project_id,
    )


class ProviderFactory(Protocol):
    """Builds the provider set of a research run."""

    async def build(
        self,
        *,
        use_cache: bool = True,
        project_id: int | None = None,
    ) -> ProviderSet: ...


@dataclass
class ProviderSet:
    """Providers used by one research run."""

    serpapi: SerpProviderProtocol | None = None
    keysso: KeysProviderProtocol | None = None
    semrush: SemrushProviderProtocol | None = None
    pages: PageFetcherProtocol | None = None
    llm: LlmClientProtocol | None = None
    cache: Cache | None = field(default=None, repr=False)
    meter: SpendMeter | None = field(default=None, repr=False)
    cooldown: ProviderCooldown | None = field(default=None, repr=False)

    async def aclose(self) -> None:
        """Release HTTP clients and cache connections."""
        providers = (self.serpapi, self.keysso, self.semrush, self.llm, self.pages)
        for provider in providers:
            closer = getattr(provider, "aclose", None)
            if callable(closer):
                await closer()
        if self.cache is not None:
            await self.cache.close()
        if self.cooldown is not None:
            await self.cooldown.aclose()
        if self.meter is not None:
            await self.meter.aclose()


class ConfiguredProviderFactory:
    """Creates providers from service settings read on every run."""

    def __init__(self, configs: ServiceConfigService, settings: Settings) -> None:
        self._configs = configs
        self._settings = settings

    async def build(
        self,
        *,
        use_cache: bool = True,
        project_id: int | None = None,
    ) -> ProviderSet:
        configs = await self._configs.all()
        meter = SpendMeter(self._settings.database_url, project_id=project_id)
        ttl = self._settings.provider_cache_ttl_seconds if use_cache else 0
        cache: Cache = RedisCache(self._settings.redis_url) if use_cache else NullCache()

        serp_config = configs[ServiceName.SERPAPI]
        serpapi = (
            SerpApiProvider(
                serp_config.api_key or "",
                base_url=serp_config.base_url,
                proxy_url=serp_config.proxy_url,
                cache=cache,
                cache_ttl=ttl,
                use_cache=use_cache,
                concurrency=ConcurrencyLimiter(5),
                meter=meter,
                project_id=project_id,
            )
            if serp_config.configured and serp_config.api_key
            else None
        )
        keysso_config = configs[ServiceName.KEYSSO]
        keysso = (
            KeysSoProvider(
                keysso_config.api_key or "",
                base_url=keysso_config.base_url,
                proxy_url=keysso_config.proxy_url,
                cache=cache,
                cache_ttl=ttl,
                use_cache=use_cache,
                limiter=RateLimiter(10, 10.0),
                meter=meter,
                project_id=project_id,
            )
            if keysso_config.configured and keysso_config.api_key
            else None
        )
        semrush_config = configs[ServiceName.SEMRUSH]
        semrush = (
            SemRushProvider(
                semrush_config.api_key or "",
                base_url=semrush_config.base_url,
                proxy_url=semrush_config.proxy_url,
                cache=cache,
                cache_ttl=ttl,
                use_cache=use_cache,
                limiter=RateLimiter(10, 1.0),
                meter=meter,
                project_id=project_id,
            )
            if semrush_config.configured and semrush_config.api_key
            else None
        )
        llm_config = configs[ServiceName.LLM]
        llm = (
            LlmProvider(
                llm_config.api_key or "",
                base_url=llm_config.base_url,
                model=llm_config.model or DEFAULT_MODEL,
                proxy_url=llm_config.proxy_url,
                meter=meter,
                project_id=project_id,
            )
            if llm_config.configured and llm_config.api_key
            else None
        )
        return ProviderSet(
            serpapi=serpapi,
            keysso=keysso,
            semrush=semrush,
            pages=PageMetaProvider(proxy_url=await self._configs.pages_proxy_url()),
            llm=llm,
            cache=cache,
            meter=meter,
            cooldown=ProviderCooldown(RedisCache(self._settings.redis_url)),
        )
