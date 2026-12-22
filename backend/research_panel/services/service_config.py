"""Read service settings from the database for provider construction."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.core.config import Settings
from research_panel.core.logging import get_logger
from research_panel.core.security import SecretCipher
from research_panel.models.app_settings import DEFAULT_PROVIDER_SPEND_RATES
from research_panel.models.enums import ServiceName
from research_panel.models.service_setting import ServiceSetting
from research_panel.modules.manifest import (
    MANIFEST_BY_ID,
    MANIFESTS,
    ModuleManifest,
    SettingType,
    normalize_semrush_api_version,
)
from research_panel.repositories.app_settings import AppSettingsRepository
from research_panel.repositories.service_setting import ServiceSettingRepository

logger = get_logger(__name__)

DEFAULT_BASE_URLS: dict[ServiceName, str] = {
    manifest.id: str(manifest.default("base_url")) for manifest in MANIFESTS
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
    api_key_v4: str | None = None
    api_version: str = "auto"
    secrets: dict[str, str] = field(default_factory=dict)

    @property
    def has_credentials(self) -> bool:
        """Whether the selected version of the service has its key."""
        if self.service is ServiceName.SEMRUSH:
            version = normalize_semrush_api_version(self.api_version)
            if version == "v4":
                return bool(self.api_key_v4)
            if version == "v3":
                return bool(self.api_key)
            return bool(self.api_key_v4 or self.api_key)
        return bool(self.api_key)

    @property
    def configured(self) -> bool:
        """Whether the service can be used for research."""
        return self.enabled and self.has_credentials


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

    async def provider_rates(self, provider: str) -> dict[str, float]:
        """Return the effective spend rates of one provider."""
        rates = dict(DEFAULT_PROVIDER_SPEND_RATES.get(provider, {}))
        row = await self._app_settings.get()
        raw = row.provider_spend_rates if row is not None else None
        if isinstance(raw, dict) and isinstance(raw.get(provider), dict):
            rates.update({str(key): float(value) for key, value in raw[provider].items()})
        return rates

    def _build(self, service: ServiceName, row: ServiceSetting | None) -> ServiceConfig:
        manifest = MANIFEST_BY_ID[service]
        base_url = str(manifest.default("base_url"))
        model = _default_model(manifest)
        proxy_url = None
        options: dict[str, Any] = {}
        enabled = True
        api_key: str | None = None
        key_unreadable = False
        secrets: dict[str, str] = {}
        if row is not None:
            base_url = row.base_url or base_url
            model = row.model or model
            enabled = bool(row.enabled)
            options = dict(row.extra or {})
            proxy_url = self._proxy_from_options(options)
            if row.api_key_encrypted:
                api_key = self._decrypt(row.api_key_encrypted, f"{service.value} key")
                key_unreadable = api_key is None
            for field in manifest.settings:
                if field.type is not SettingType.SECRET or field.key in {"api_key", "proxy_url"}:
                    continue
                encrypted = _as_optional_str(options.get(f"{field.key}_encrypted"))
                if encrypted is None:
                    continue
                value = self._decrypt(encrypted, f"{service.value} {field.key}")
                if value is None:
                    key_unreadable = True
                    continue
                secrets[field.key] = value
        api_version = (
            normalize_semrush_api_version(options.get("api_version"))
            if service is ServiceName.SEMRUSH
            else "auto"
        )
        return ServiceConfig(
            service=service,
            api_key=api_key,
            base_url=base_url,
            model=model,
            enabled=enabled,
            proxy_url=proxy_url,
            key_unreadable=key_unreadable,
            options=options,
            api_key_v4=secrets.get("api_key_v4"),
            api_version=api_version,
            secrets=secrets,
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


def _default_model(manifest: ModuleManifest) -> str | None:
    value = manifest.default("model")
    return str(value) if value is not None else None


def _as_optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
