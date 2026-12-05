"""Read service settings from the database for provider construction."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.core.config import Settings
from research_panel.core.logging import get_logger
from research_panel.core.security import SecretCipher
from research_panel.models.enums import ServiceName
from research_panel.models.service_setting import ServiceSetting
from research_panel.providers.llm import DEFAULT_BASE_URL as LLM_DEFAULT_BASE_URL
from research_panel.providers.llm import DEFAULT_MODEL as LLM_DEFAULT_MODEL
from research_panel.repositories.app_settings import AppSettingsRepository
from research_panel.repositories.service_setting import ServiceSettingRepository

logger = get_logger(__name__)

DEFAULT_BASE_URLS: dict[ServiceName, str] = {
    ServiceName.SERPAPI: "https://serpapi.com",
    ServiceName.KEYSSO: "https://api.keys.so",
    ServiceName.SEMRUSH: "https://api.semrush.com",
    ServiceName.LLM: LLM_DEFAULT_BASE_URL,
}


@dataclass(frozen=True, slots=True)
class ServiceConfig:
    """Effective settings of an external service."""

    service: ServiceName
    api_key: str | None
    base_url: str
    model: str | None = None
    enabled: bool = True
    proxy_url: str | None = None
    key_unreadable: bool = False
    options: dict[str, Any] = field(default_factory=dict)

    @property
    def configured(self) -> bool:
        """Whether the service can be used for research."""
        return self.enabled and bool(self.api_key)


class ServiceConfigService:
    """Reads service settings on every use, so changes apply without a restart."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._repository = ServiceSettingRepository(session)
        self._app_settings = AppSettingsRepository(session)

    async def get(self, service: ServiceName) -> ServiceConfig:
        """Return the effective config of one service."""
        row = await self._repository.get_by_service(service)
        return self._build(service, row)

    async def all(self) -> dict[ServiceName, ServiceConfig]:
        """Return effective configs of every service."""
        rows = {row.service: row for row in await self._repository.list_all()}
        return {service: self._build(service, rows.get(service)) for service in ServiceName}

    async def pages_proxy_url(self) -> str | None:
        """Return the decrypted application proxy used for page fetching."""
        row = await self._app_settings.get()
        if row is None or not row.pages_proxy_url_encrypted:
            return None
        return self._decrypt(row.pages_proxy_url_encrypted, "pages proxy")

    def _build(self, service: ServiceName, row: ServiceSetting | None) -> ServiceConfig:
        base_url = DEFAULT_BASE_URLS[service]
        model = LLM_DEFAULT_MODEL if service is ServiceName.LLM else None
        proxy_url = None
        options: dict[str, Any] = {}
        enabled = True
        api_key: str | None = None
        key_unreadable = False
        if row is not None:
            base_url = row.base_url or base_url
            model = row.model or model
            enabled = bool(row.enabled)
            options = dict(row.extra or {})
            proxy_url = self._proxy_from_options(options)
            if row.api_key_encrypted:
                api_key = self._decrypt(row.api_key_encrypted, f"{service.value} key")
                key_unreadable = api_key is None
        return ServiceConfig(
            service=service,
            api_key=api_key,
            base_url=base_url,
            model=model,
            enabled=enabled,
            proxy_url=proxy_url,
            key_unreadable=key_unreadable,
            options=options,
        )

    def _proxy_from_options(self, options: dict[str, Any]) -> str | None:
        encrypted = _as_optional_str(options.get("proxy_url_encrypted"))
        if encrypted is not None:
            return self._decrypt(encrypted, "service proxy")
        return _as_optional_str(options.get("proxy_url"))

    def _decrypt(self, encrypted: str, label: str) -> str | None:
        cipher = SecretCipher(self._settings.secret_key.get_secret_value())
        try:
            return cipher.decrypt(encrypted)
        except ValueError:
            logger.warning("cannot decrypt %s: wrong SECRET_KEY", label)
            return None


def _as_optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
