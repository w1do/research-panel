"""Service and application settings management."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.core.config import Settings
from research_panel.core.exceptions import UpstreamError, ValidationFailed
from research_panel.core.logging import get_logger
from research_panel.core.security import SecretCipher, mask_proxy_url, mask_secret
from research_panel.models.app_settings import (
    DEFAULT_COMPETITOR_AUTOADD_THRESHOLD,
    DEFAULT_COMPETITOR_EXCLUDE_DOMAINS,
    DEFAULT_COMPETITOR_MIN_SOURCES,
    DEFAULT_COMPETITOR_PORTAL_PAGESININDEX,
    DEFAULT_COMPETITOR_PORTAL_VIS,
    DEFAULT_COMPETITOR_SERP_KEYWORDS,
    DEFAULT_PROVIDER_SPEND_LIMITS,
    DEFAULT_PROVIDER_SPEND_RATES,
    DEFAULT_PROVIDER_SPEND_WARN_PERCENT,
    DEFAULT_RETENTION_DAYS,
    AppSettings,
)
from research_panel.models.enums import Actor, ServiceName
from research_panel.models.service_setting import ServiceSetting
from research_panel.modules.manifest import MANIFESTS
from research_panel.providers.base import CheckResult, ProviderError, code_for_provider_error
from research_panel.providers.breaker import build_provider_cooldown
from research_panel.providers.llm import DEFAULT_MODEL as LLM_DEFAULT_MODEL
from research_panel.providers.llm import LlmProvider
from research_panel.providers.registry import build_check_provider
from research_panel.repositories.app_settings import AppSettingsRepository
from research_panel.repositories.service_setting import ServiceSettingRepository
from research_panel.schemas.settings import (
    AppSettingsRead,
    AppSettingsUpdate,
    LlmModelRead,
    ServiceCheckRead,
    ServiceCheckRequest,
    ServiceSettingRead,
    ServiceSettingUpdate,
)
from research_panel.services.audit import AuditService
from research_panel.services.service_config import DEFAULT_BASE_URLS, ServiceConfig, ServiceConfigService
from research_panel.services.spend import SpendMeter

logger = get_logger(__name__)

CHECK_TIMEOUT = 20.0
SERVICE_TITLES: dict[ServiceName, str] = {manifest.id: manifest.name for manifest in MANIFESTS}
WARNING_UNREADABLE = "Ключ не расшифровывается — введите заново"
WARNING_DISABLED = "Сервис выключен"
WARNING_NO_KEY = "Ключ не задан — источник недоступен в поиске"
WARNING_LLM_NO_KEY = "Ключ не задан — рекомендации недоступны"


class SettingsService:
    """CRUD and connection checks for services and application settings."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._cipher = SecretCipher(settings.secret_key.get_secret_value())
        self._services = ServiceSettingRepository(session)
        self._app_settings = AppSettingsRepository(session)
        self._configs = ServiceConfigService(session, settings)
        self._audit = AuditService(session)

    async def list_services(self) -> list[ServiceSettingRead]:
        """Return all four services in a stable order."""
        configs = await self._configs.all()
        rows = {row.service: row for row in await self._services.list_all()}
        return [self._read(configs[service], rows.get(service)) for service in ServiceName]

    async def get_service(self, service: ServiceName) -> ServiceSettingRead:
        """Return one service, with defaults when it was never saved."""
        config = await self._configs.get(service)
        row = await self._services.get_by_service(service)
        return self._read(config, row)

    async def update_service(
        self,
        service: ServiceName,
        payload: ServiceSettingUpdate,
        *,
        actor: Actor,
        extra_changes: Mapping[str, tuple[str, Any]] | None = None,
    ) -> ServiceSettingRead:
        """Apply a partial update; secrets are encrypted and never returned."""
        fields = payload.model_fields_set
        if not fields and not extra_changes:
            message = "Не передано ни одного поля для обновления"
            raise ValidationFailed(message)
        if "model" in fields and service is not ServiceName.LLM:
            message = "Поле model доступно только для LLM"
            raise ValidationFailed(message)
        if ("api_key_v4" in fields or "api_version" in fields) and service is not ServiceName.SEMRUSH:
            message = "Поля api_key_v4 и api_version доступны только для semrush"
            raise ValidationFailed(message)
        actionable = (
            payload.api_key is not None
            or payload.clear_api_key
            or bool(fields - {"api_key", "clear_api_key"})
            or bool(extra_changes)
        )
        if not actionable:
            config = await self._configs.get(service)
            row = await self._services.get_by_service(service)
            return self._read(config, row)
        row = await self._services.get_by_service(service)
        if row is None:
            row = ServiceSetting(service=service, enabled=True, extra={})
            self._session.add(row)
            await self._session.flush()
        extra = dict(row.extra or {})
        changed: list[str] = []
        markers: dict[str, str] = {}

        if payload.api_key is not None:
            row.api_key_encrypted = self._cipher.encrypt(payload.api_key.get_secret_value())
            changed.append("api_key")
            markers["api_key"] = "set"
        elif payload.clear_api_key:
            row.api_key_encrypted = None
            changed.append("api_key")
            markers["api_key"] = "cleared"

        if "api_key_v4" in fields:
            if payload.api_key_v4 is None:
                extra.pop("api_key_v4_encrypted", None)
                markers["api_key_v4"] = "cleared"
            else:
                extra["api_key_v4_encrypted"] = self._cipher.encrypt(payload.api_key_v4.get_secret_value())
                markers["api_key_v4"] = "set"
            changed.append("api_key_v4")
        if "api_version" in fields:
            if payload.api_version is None:
                extra.pop("api_version", None)
                markers["api_version"] = "cleared"
            else:
                extra["api_version"] = payload.api_version
                markers["api_version"] = "set"
            changed.append("api_version")

        if "base_url" in fields:
            row.base_url = payload.base_url
            changed.append("base_url")
        if "model" in fields:
            row.model = payload.model
            changed.append("model")
        if "proxy_url" in fields:
            if payload.proxy_url is None:
                extra.pop("proxy_url_encrypted", None)
                extra.pop("proxy_url", None)
                markers["proxy_url"] = "cleared"
            else:
                extra["proxy_url_encrypted"] = self._cipher.encrypt(payload.proxy_url.get_secret_value())
                extra.pop("proxy_url", None)
                markers["proxy_url"] = "set"
            changed.append("proxy_url")
        if "enabled" in fields:
            row.enabled = bool(payload.enabled)
            changed.append("enabled")

        for key, (kind, value) in (extra_changes or {}).items():
            changed.append(key)
            if value is None:
                extra.pop(f"{key}_encrypted", None)
                extra.pop(key, None)
                markers[key] = "cleared"
                continue
            if kind == "secret":
                extra[f"{key}_encrypted"] = self._cipher.encrypt(str(value))
                extra.pop(key, None)
            else:
                extra[key] = value
            markers[key] = "set"

        if changed:
            extra.pop("last_check", None)
        row.extra = extra
        await self._session.flush()
        audit_payload: dict[str, Any] = {"fields": changed, **markers}
        await self._audit.record(
            actor=actor,
            action="settings.service.update",
            entity="service_setting",
            entity_id=row.id,
            payload=audit_payload,
        )
        await self._session.commit()
        await self._session.refresh(row)
        await self._reset_cooldown(service)
        config = await self._configs.get(service)
        return self._read(config, row)

    async def test_service(
        self,
        service: ServiceName,
        overrides: ServiceCheckRequest,
        *,
        actor: Actor,
    ) -> ServiceCheckRead:
        """Check a service connection using saved or unsaved settings."""
        config = await self._configs.get(service)
        overrides_used = bool(overrides.model_fields_set)
        api_key = overrides.api_key.get_secret_value() if overrides.api_key is not None else config.api_key
        api_key_v4 = (
            overrides.api_key_v4.get_secret_value() if overrides.api_key_v4 is not None else config.api_key_v4
        )
        api_version = overrides.api_version or config.api_version
        base_url = overrides.base_url or config.base_url
        model = overrides.model or config.model
        proxy_url = (
            overrides.proxy_url.get_secret_value() if overrides.proxy_url is not None else config.proxy_url
        )
        effective = ServiceConfig(
            service=service,
            api_key=api_key,
            base_url=base_url,
            model=model,
            enabled=config.enabled,
            proxy_url=proxy_url,
            key_unreadable=config.key_unreadable,
            options=config.options,
            api_key_v4=api_key_v4,
            api_version=api_version,
            secrets=config.secrets,
        )
        checked_at = datetime.now(tz=UTC)
        started = time.monotonic()
        if not effective.has_credentials:
            result = CheckResult(
                status="warning",
                message="Ключ не задан",
                code="not_configured",
            )
        else:
            result = await self._run_check(effective)
        latency_ms = int((time.monotonic() - started) * 1000)
        check = ServiceCheckRead(
            service=service,
            status=result.status,
            code=result.code,
            message=result.message,
            checked_at=checked_at,
            latency_ms=latency_ms,
        )
        row = await self._services.get_by_service(service)
        if not overrides_used and row is not None:
            extra = dict(row.extra or {})
            extra["last_check"] = {
                "status": check.status,
                "code": check.code,
                "message": check.message,
                "checked_at": check.checked_at.isoformat(),
                "latency_ms": check.latency_ms,
            }
            row.extra = extra
            await self._session.flush()
        if result.status == "ok":
            await self._reset_cooldown(service)
        await self._audit.record(
            actor=actor,
            action="settings.service.test",
            entity="service_setting",
            entity_id=row.id if row is not None else None,
            payload={"status": check.status, "code": check.code},
        )
        await self._session.commit()
        return check

    async def list_llm_models(self) -> list[LlmModelRead]:
        """Return models advertised by the configured LLM endpoint."""
        config = await self._configs.get(ServiceName.LLM)
        if not config.api_key:
            message = (
                "Ключ LLM не расшифровывается — введите его заново"
                if config.key_unreadable
                else "LLM не настроен — добавьте ключ OpenCode Go"
            )
            raise ValidationFailed(message, code="llm_not_configured")
        meter = SpendMeter(self._settings.database_url, project_id=0)
        provider = build_check_provider(
            ServiceName.LLM,
            config,
            meter=meter,
            project_id=0,
        )
        if not isinstance(provider, LlmProvider):  # pragma: no cover - guarded above
            message = "LLM не настроен — добавьте ключ OpenCode Go"
            raise ValidationFailed(message, code="llm_not_configured")
        try:
            models = await asyncio.wait_for(provider.list_models(), timeout=CHECK_TIMEOUT)
        except TimeoutError as error:
            message = "LLM не ответил за отведённое время"
            raise UpstreamError(message) from error
        except ProviderError as error:
            raise UpstreamError(error.message) from error
        finally:
            await provider.aclose()
            await meter.aclose()
        return [LlmModelRead(id=item["id"], name=item["name"]) for item in models]

    async def get_app(self) -> AppSettingsRead:
        """Return application settings with defaults when the row is absent."""
        row = await self._app_settings.get()
        pages_proxy = self._pages_proxy(row)
        return AppSettingsRead(
            retention_days=row.retention_days if row is not None else DEFAULT_RETENTION_DAYS,
            has_pages_proxy=pages_proxy is not None,
            pages_proxy_url_masked=mask_proxy_url(pages_proxy),
            timezone=self._settings.tz,
            monitoring_schedule="00:00",
            competitor_exclude_domains=list(
                row.competitor_exclude_domains
                if row is not None and row.competitor_exclude_domains is not None
                else DEFAULT_COMPETITOR_EXCLUDE_DOMAINS
            ),
            competitor_autoadd_threshold=(
                row.competitor_autoadd_threshold if row is not None else DEFAULT_COMPETITOR_AUTOADD_THRESHOLD
            ),
            competitor_serp_keywords=(
                row.competitor_serp_keywords if row is not None else DEFAULT_COMPETITOR_SERP_KEYWORDS
            ),
            competitor_min_sources=(
                row.competitor_min_sources if row is not None else DEFAULT_COMPETITOR_MIN_SOURCES
            ),
            competitor_portal_pagesinindex=(
                row.competitor_portal_pagesinindex
                if row is not None
                else DEFAULT_COMPETITOR_PORTAL_PAGESININDEX
            ),
            competitor_portal_vis=(
                row.competitor_portal_vis if row is not None else DEFAULT_COMPETITOR_PORTAL_VIS
            ),
            provider_spend_limits=_spend_limits(row),
            provider_spend_rates=_spend_rates(row),
            provider_spend_warn_percent=(
                row.provider_spend_warn_percent if row is not None else DEFAULT_PROVIDER_SPEND_WARN_PERCENT
            ),
            updated_at=row.updated_at if row is not None else None,
        )

    async def update_app(self, payload: AppSettingsUpdate, *, actor: Actor) -> AppSettingsRead:
        """Apply a partial update to application settings."""
        fields = payload.model_fields_set
        if not fields:
            message = "Не передано ни одного поля для обновления"
            raise ValidationFailed(message)
        row = await self._app_settings.get()
        if row is None:
            row = AppSettings(retention_days=DEFAULT_RETENTION_DAYS)
            self._session.add(row)
            await self._session.flush()
        if "retention_days" in fields and payload.retention_days is not None:
            row.retention_days = payload.retention_days
        if "competitor_exclude_domains" in fields and payload.competitor_exclude_domains is not None:
            row.competitor_exclude_domains = payload.competitor_exclude_domains
        if "competitor_autoadd_threshold" in fields and payload.competitor_autoadd_threshold is not None:
            row.competitor_autoadd_threshold = payload.competitor_autoadd_threshold
        if "competitor_serp_keywords" in fields and payload.competitor_serp_keywords is not None:
            row.competitor_serp_keywords = payload.competitor_serp_keywords
        if "competitor_min_sources" in fields and payload.competitor_min_sources is not None:
            row.competitor_min_sources = payload.competitor_min_sources
        if "competitor_portal_pagesinindex" in fields and payload.competitor_portal_pagesinindex is not None:
            row.competitor_portal_pagesinindex = payload.competitor_portal_pagesinindex
        if "competitor_portal_vis" in fields and payload.competitor_portal_vis is not None:
            row.competitor_portal_vis = payload.competitor_portal_vis
        if "provider_spend_limits" in fields and payload.provider_spend_limits is not None:
            row.provider_spend_limits = payload.provider_spend_limits
        if "provider_spend_rates" in fields and payload.provider_spend_rates is not None:
            row.provider_spend_rates = payload.provider_spend_rates
        if "provider_spend_warn_percent" in fields and payload.provider_spend_warn_percent is not None:
            row.provider_spend_warn_percent = payload.provider_spend_warn_percent
        markers: dict[str, str] = {}
        if "pages_proxy_url" in fields:
            if payload.pages_proxy_url is None:
                row.pages_proxy_url_encrypted = None
                markers["pages_proxy_url"] = "cleared"
            else:
                row.pages_proxy_url_encrypted = self._cipher.encrypt(
                    payload.pages_proxy_url.get_secret_value()
                )
                markers["pages_proxy_url"] = "set"
        await self._session.flush()
        await self._audit.record(
            actor=actor,
            action="settings.app.update",
            entity="app_settings",
            entity_id=row.id,
            payload={"fields": sorted(fields), **markers},
        )
        await self._session.commit()
        await self._session.refresh(row)
        if "provider_spend_limits" in fields:
            await self._reset_spend_cooldowns()
        return await self.get_app()

    async def _run_check(self, config: ServiceConfig) -> CheckResult:
        meter = SpendMeter(self._settings.database_url, project_id=0)
        provider = build_check_provider(
            config.service,
            config,
            meter=meter,
            project_id=0,
        )
        if provider is None:  # pragma: no cover - guarded by caller
            await meter.aclose()
            return CheckResult(status="warning", message="Ключ не задан", code="not_configured")
        try:
            return await asyncio.wait_for(provider.check_connection(), timeout=CHECK_TIMEOUT)
        except TimeoutError:
            message = "Превышено время ожидания проверки (20 секунд)"
            return CheckResult(status="error", message=message, code="unavailable")
        except ProviderError as error:
            return CheckResult(
                status="error",
                message=error.message,
                code=code_for_provider_error(error.kind),
            )
        finally:
            await provider.aclose()
            await meter.aclose()

    async def _reset_cooldown(self, service: ServiceName) -> None:
        """Снять паузу провайдера: настройки изменились или подключение работает."""
        cooldown = build_provider_cooldown(self._settings)
        try:
            await cooldown.reset(service.value)
        finally:
            await cooldown.aclose()

    async def _reset_spend_cooldowns(self) -> None:
        """Снять паузу по лимиту расходов: пользователь изменил лимиты."""
        cooldown = build_provider_cooldown(self._settings)
        try:
            for service in (ServiceName.SERPAPI, ServiceName.KEYSSO, ServiceName.SEMRUSH):
                await cooldown.reset(service.value)
        finally:
            await cooldown.aclose()

    def _pages_proxy(self, row: AppSettings | None) -> str | None:
        if row is None or not row.pages_proxy_url_encrypted:
            return None
        try:
            return self._cipher.decrypt(row.pages_proxy_url_encrypted)
        except ValueError:
            logger.warning("cannot decrypt pages proxy: wrong SECRET_KEY")
            return None

    def _read(
        self,
        config: ServiceConfig,
        row: ServiceSetting | None,
    ) -> ServiceSettingRead:
        has_key = row is not None and row.api_key_encrypted is not None
        has_key_v4 = row is not None and bool((row.extra or {}).get("api_key_v4_encrypted"))
        warning: str | None = None
        if config.key_unreadable:
            warning = WARNING_UNREADABLE
        elif not config.enabled:
            warning = WARNING_DISABLED
        elif not config.has_credentials:
            warning = WARNING_LLM_NO_KEY if config.service is ServiceName.LLM else WARNING_NO_KEY
        return ServiceSettingRead(
            service=config.service,
            title=SERVICE_TITLES[config.service],
            enabled=config.enabled,
            configured=config.configured,
            has_key=has_key,
            has_key_v4=has_key_v4,
            api_key_masked=mask_secret(config.api_key),
            api_key_v4_masked=mask_secret(config.api_key_v4),
            api_version=config.api_version,
            base_url=config.base_url,
            default_base_url=DEFAULT_BASE_URLS[config.service],
            model=config.model if config.service is ServiceName.LLM else None,
            default_model=LLM_DEFAULT_MODEL if config.service is ServiceName.LLM else None,
            has_proxy=config.proxy_url is not None,
            proxy_url_masked=mask_proxy_url(config.proxy_url),
            warning=warning,
            last_check=_last_check(config, config.service),
            updated_at=row.updated_at if row is not None else None,
        )


def _last_check(config: ServiceConfig, service: ServiceName) -> ServiceCheckRead | None:
    raw = config.options.get("last_check")
    if not isinstance(raw, dict):
        return None
    try:
        return ServiceCheckRead(
            service=service,
            status=raw["status"],
            code=raw.get("code"),
            message=str(raw.get("message") or ""),
            checked_at=datetime.fromisoformat(str(raw["checked_at"])),
            latency_ms=int(raw.get("latency_ms") or 0),
        )
    except (KeyError, TypeError, ValueError):
        return None


def _spend_limits(row: Any) -> dict[str, float]:
    if row is None:
        return dict(DEFAULT_PROVIDER_SPEND_LIMITS)
    raw = row.provider_spend_limits
    return dict(raw) if isinstance(raw, dict) else {}


def _spend_rates(row: Any) -> dict[str, dict[str, float]]:
    rates = {key: dict(value) for key, value in DEFAULT_PROVIDER_SPEND_RATES.items()}
    raw = row.provider_spend_rates if row is not None else None
    if isinstance(raw, dict):
        for provider, values in raw.items():
            if isinstance(values, dict):
                rates.setdefault(str(provider), {}).update(
                    {str(operation): float(rate) for operation, rate in values.items()}
                )
    return rates
