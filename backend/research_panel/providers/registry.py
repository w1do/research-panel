"""Provider factory building adapters from database service settings."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from research_panel.core.config import Settings
from research_panel.models.enums import ServiceName
from research_panel.modules.manifest import (
    MANIFESTS,
    Capability,
    ModuleManifest,
    get_manifest,
    manifests_for_capability,
)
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
ModuleProvider = SerpProviderProtocol | KeysProviderProtocol | SemrushProviderProtocol | LlmClientProtocol


def build_check_provider(
    service: ServiceName,
    config: ServiceConfig,
    *,
    meter: CreditMeter | None = None,
    project_id: int | None = None,
) -> CheckProvider | None:
    """Build one provider for a connection check without caching or limits."""
    if service is ServiceName.SEMRUSH:
        if not config.has_credentials:
            return None
        return SemRushProvider(
            config.api_key or "",
            api_key_v4=config.api_key_v4,
            api_version=config.api_version,
            base_url=config.base_url,
            proxy_url=config.proxy_url,
            cache=NullCache(),
            use_cache=False,
            meter=meter,
            project_id=project_id,
        )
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
    active_modules: frozenset[ServiceName] | None = field(default=None, repr=False)

    def restrict(self, modules: set[ServiceName] | frozenset[ServiceName]) -> None:
        """Limit capability routing to modules enabled in settings."""
        self.active_modules = frozenset(modules)

    def provider(self, module: str | ServiceName) -> ModuleProvider | None:
        """Return the provider of an enabled module, if it was built."""
        manifest = get_manifest(module)
        if manifest is None:
            return None
        if self.active_modules is not None and manifest.id not in self.active_modules:
            return None
        if manifest.id is ServiceName.SERPAPI:
            return self.serpapi
        if manifest.id is ServiceName.KEYSSO:
            return self.keysso
        if manifest.id is ServiceName.SEMRUSH:
            return self.semrush
        return self.llm

    def for_capability(self, capability: Capability) -> list[tuple[ModuleManifest, ModuleProvider]]:
        """Return providers of a capability ordered by manifest priority."""
        entries: list[tuple[ModuleManifest, ModuleProvider]] = []
        for manifest in manifests_for_capability(capability):
            provider = self.provider(manifest.id)
            if provider is not None:
                entries.append((manifest, provider))
        return entries

    def first_for(self, capability: Capability) -> tuple[ModuleManifest, ModuleProvider] | None:
        """Return the highest-priority provider of a capability."""
        entries = self.for_capability(capability)
        return entries[0] if entries else None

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

        serpapi: SerpProviderProtocol | None = None
        keysso: KeysProviderProtocol | None = None
        semrush: SemrushProviderProtocol | None = None
        llm: LlmClientProtocol | None = None
        for manifest in MANIFESTS:
            config = configs[manifest.id]
            if not config.configured:
                continue
            if manifest.id is ServiceName.SERPAPI:
                if not config.api_key:
                    continue
                serpapi = SerpApiProvider(
                    config.api_key,
                    base_url=config.base_url,
                    proxy_url=config.proxy_url,
                    cache=cache,
                    cache_ttl=ttl,
                    use_cache=use_cache,
                    concurrency=ConcurrencyLimiter(5),
                    meter=meter,
                    project_id=project_id,
                )
            elif manifest.id is ServiceName.KEYSSO:
                if not config.api_key:
                    continue
                keysso = KeysSoProvider(
                    config.api_key,
                    base_url=config.base_url,
                    proxy_url=config.proxy_url,
                    cache=cache,
                    cache_ttl=ttl,
                    use_cache=use_cache,
                    limiter=RateLimiter(10, 10.0),
                    meter=meter,
                    project_id=project_id,
                )
            elif manifest.id is ServiceName.SEMRUSH:
                rates = await self._configs.provider_rates(ServiceName.SEMRUSH.value)
                semrush = SemRushProvider(
                    config.api_key or "",
                    api_key_v4=config.api_key_v4,
                    api_version=config.api_version,
                    rates=rates,
                    base_url=config.base_url,
                    proxy_url=config.proxy_url,
                    cache=cache,
                    cache_ttl=ttl,
                    use_cache=use_cache,
                    limiter=RateLimiter(10, 1.0),
                    meter=meter,
                    project_id=project_id,
                )
            else:
                if not config.api_key:
                    continue
                llm = LlmProvider(
                    config.api_key,
                    base_url=config.base_url,
                    model=config.model or DEFAULT_MODEL,
                    proxy_url=config.proxy_url,
                    meter=meter,
                    project_id=project_id,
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


def build_llm_provider(config: ServiceConfig, *, model: str | None = None) -> LlmProvider | None:
    """Build the LLM provider of an enabled and configured module."""
    manifest = get_manifest(ServiceName.LLM)
    if manifest is None or not config.configured or not config.api_key:
        return None
    default_model = str(manifest.default("model") or DEFAULT_MODEL)
    return LlmProvider(
        config.api_key,
        base_url=config.base_url,
        model=model or config.model or default_model,
        proxy_url=config.proxy_url,
    )
