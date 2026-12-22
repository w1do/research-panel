"""Reading, updating and checking provider modules."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import SecretStr, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.core.config import Settings
from research_panel.core.exceptions import NotFound, ValidationFailed
from research_panel.core.security import mask_proxy_url, mask_secret
from research_panel.models.enums import Actor
from research_panel.modules.manifest import (
    MANIFESTS,
    ModuleManifest,
    SettingField,
    SettingType,
    get_manifest,
)
from research_panel.providers.breaker import CooldownState, build_provider_cooldown
from research_panel.schemas.modules import (
    ModuleRead,
    ModuleSettingRead,
    ModuleState,
    ModuleTestRead,
    ModuleUpdate,
)
from research_panel.schemas.settings import (
    ServiceCheckRead,
    ServiceCheckRequest,
    ServiceSettingUpdate,
)
from research_panel.services.service_config import ServiceConfig, ServiceConfigService
from research_panel.services.settings import SettingsService


class ModuleService:
    """CRUD, masks, state and checks of provider modules."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._settings = settings
        self._configs = ServiceConfigService(session, settings)
        self._settings_service = SettingsService(session, settings)

    async def list_modules(self) -> list[ModuleRead]:
        """Return every module manifest in stable order."""
        configs = await self._configs.all()
        cooldown = build_provider_cooldown(self._settings)
        try:
            reads: list[ModuleRead] = []
            for manifest in MANIFESTS:
                active = await cooldown.active(manifest.id.value)
                reads.append(self._read(manifest, configs[manifest.id], active))
            return reads
        finally:
            await cooldown.aclose()

    async def get_module(self, module_id: str) -> ModuleRead:
        """Return one module or raise :class:`NotFound`."""
        manifest = _require_manifest(module_id)
        config = await self._configs.get(manifest.id)
        cooldown = build_provider_cooldown(self._settings)
        try:
            active = await cooldown.active(manifest.id.value)
        finally:
            await cooldown.aclose()
        return self._read(manifest, config, active)

    async def update_module(
        self,
        module_id: str,
        payload: ModuleUpdate,
        *,
        actor: Actor,
    ) -> ModuleRead:
        """Apply enabled and schema-checked settings; secrets stay write-only."""
        manifest = _require_manifest(module_id)
        values, extra_changes = self._update_values(manifest, payload)
        if not values and not extra_changes:
            message = "Не передано ни одного поля для обновления"
            raise ValidationFailed(message)
        try:
            update = ServiceSettingUpdate(**values)
        except ValidationError as error:
            raise ValidationFailed(_validation_message(error)) from error
        await self._settings_service.update_service(
            manifest.id,
            update,
            actor=actor,
            extra_changes=extra_changes or None,
        )
        return await self.get_module(manifest.id.value)

    async def test_module(self, module_id: str, *, actor: Actor) -> ModuleTestRead:
        """Check a module connection even when the module is disabled."""
        manifest = _require_manifest(module_id)
        check = await self._settings_service.test_service(
            manifest.id,
            ServiceCheckRequest(),
            actor=actor,
        )
        return ModuleTestRead(
            status=check.status,
            message=check.message,
            latency_ms=check.latency_ms,
        )

    def _update_values(
        self,
        manifest: ModuleManifest,
        payload: ModuleUpdate,
    ) -> tuple[dict[str, Any], dict[str, tuple[str, Any]]]:
        values: dict[str, Any] = {}
        extra_changes: dict[str, tuple[str, Any]] = {}
        fields = payload.model_fields_set
        if "settings" in fields and payload.settings is not None:
            for key, value in payload.settings.items():
                field = manifest.field(key)
                if field is None:
                    message = f"Неизвестная настройка модуля {manifest.id.value}: {key}"
                    raise ValidationFailed(message)
                normalized = _validate_setting(manifest, field, value)
                _apply_setting(values, extra_changes, field, normalized)
        if "enabled" in fields and payload.enabled is not None:
            values["enabled"] = payload.enabled
        return values, extra_changes

    def _read(
        self,
        manifest: ModuleManifest,
        config: ServiceConfig,
        cooldown: CooldownState | None,
    ) -> ModuleRead:
        last_check = _last_check(manifest, config)
        return ModuleRead(
            id=manifest.id.value,
            name=manifest.name,
            description=manifest.description,
            capabilities=list(manifest.capabilities),
            priority=manifest.priority,
            enabled=config.enabled,
            configured=config.configured,
            state=_state(config, last_check, cooldown),
            settings=[_setting_read(manifest, field, config) for field in manifest.settings],
            last_check=last_check,
            cooldown_until=cooldown.until if cooldown is not None else None,
        )


def _require_manifest(module_id: str) -> ModuleManifest:
    manifest = get_manifest(module_id)
    if manifest is None:
        message = "Модуль не найден"
        raise NotFound(message)
    return manifest


def _state(
    config: ServiceConfig,
    last_check: ServiceCheckRead | None,
    cooldown: CooldownState | None,
) -> ModuleState:
    if cooldown is not None:
        return "paused"
    if not config.enabled:
        return "paused"
    if not config.configured:
        return "unconfigured"
    if last_check is not None and last_check.status != "ok":
        return "error"
    return "ok"


def _setting_read(
    manifest: ModuleManifest,
    field: SettingField,
    config: ServiceConfig,
) -> ModuleSettingRead:
    value: Any = None
    masked: str | None = None
    if field.type is SettingType.SECRET:
        raw = _secret_value(field, config)
        masked = mask_proxy_url(raw) if field.key == "proxy_url" else mask_secret(raw)
    else:
        value = _plain_value(field, config)
    return ModuleSettingRead(
        key=field.key,
        label=field.label,
        type=field.type,
        value=value,
        masked=masked,
        default=field.default,
        required=field.required,
        hint=field.hint,
        options=list(field.options),
    )


def _secret_value(field: SettingField, config: ServiceConfig) -> str | None:
    if field.key == "api_key":
        return config.api_key
    if field.key == "proxy_url":
        return config.proxy_url
    if field.key == "api_key_v4":
        return config.api_key_v4
    return config.secrets.get(field.key)


def _plain_value(field: SettingField, config: ServiceConfig) -> Any:
    if field.key == "base_url":
        return config.base_url
    if field.key == "model":
        return config.model
    if field.key == "api_version":
        return config.api_version
    return config.options.get(field.key, field.default)


def _last_check(manifest: ModuleManifest, config: ServiceConfig) -> ServiceCheckRead | None:
    raw = config.options.get("last_check")
    if not isinstance(raw, dict):
        return None
    try:
        return ServiceCheckRead(
            service=manifest.id,
            status=raw["status"],
            code=raw.get("code"),
            message=str(raw.get("message") or ""),
            checked_at=datetime.fromisoformat(str(raw["checked_at"])),
            latency_ms=int(raw.get("latency_ms") or 0),
        )
    except (KeyError, TypeError, ValueError):
        return None


def _validate_setting(manifest: ModuleManifest, field: SettingField, value: Any) -> Any:
    if value is None:
        return None
    if field.type is SettingType.SECRET:
        if not isinstance(value, str):
            message = f"Настройка {field.key} должна быть строкой"
            raise ValidationFailed(message)
        text = value.strip()
        if not text:
            message = f"Настройка {field.key} не может быть пустой"
            raise ValidationFailed(message)
        return text
    if field.type in (SettingType.URL, SettingType.TEXT):
        if not isinstance(value, str):
            message = f"Настройка {field.key} должна быть строкой"
            raise ValidationFailed(message)
        return value
    if field.type is SettingType.SELECT:
        if not isinstance(value, str):
            message = f"Настройка {field.key} должна быть строкой"
            raise ValidationFailed(message)
        if field.options and value not in field.options:
            message = f"Настройка {field.key} должна быть одной из: {', '.join(field.options)}"
            raise ValidationFailed(message)
        return value
    if field.type is SettingType.NUMBER:
        if isinstance(value, bool) or not isinstance(value, int | float):
            message = f"Настройка {field.key} должна быть числом"
            raise ValidationFailed(message)
        return value
    if not isinstance(value, bool):
        message = f"Настройка {field.key} должна быть логическим значением"
        raise ValidationFailed(message)
    return value


def _apply_setting(
    values: dict[str, Any],
    extra_changes: dict[str, tuple[str, Any]],
    field: SettingField,
    value: Any,
) -> None:
    if field.key == "api_key":
        if value is None:
            values["clear_api_key"] = True
        else:
            values["api_key"] = SecretStr(str(value))
        return
    if field.key == "proxy_url":
        values["proxy_url"] = SecretStr(str(value)) if value is not None else None
        return
    if field.key in {"base_url", "model"}:
        values[field.key] = value
        return
    if field.type is SettingType.SECRET:
        extra_changes[field.key] = ("secret", value)
        return
    if field.type in (SettingType.SELECT, SettingType.BOOLEAN, SettingType.NUMBER, SettingType.TEXT):
        extra_changes[field.key] = ("plain", value)
        return
    message = f"Настройка {field.key} не поддерживается хранилищем модулей"
    raise ValidationFailed(message)


def _validation_message(error: ValidationError) -> str:
    first = error.errors()[0]
    message = str(first.get("msg") or "Некорректное значение настройки")
    return message.removeprefix("Value error, ")
