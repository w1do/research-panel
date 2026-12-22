"""Contracts of provider modules."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from research_panel.modules.manifest import Capability, SettingType
from research_panel.schemas.settings import ServiceCheckRead

ModuleState = Literal["ok", "paused", "unconfigured", "error"]
ModuleCheckStatus = Literal["ok", "warning", "error"]


class ModuleSettingRead(BaseModel):
    """Поле настроек модуля с действующим значением или маской секрета."""

    key: str = Field(
        description="Ключ настройки в манифесте модуля.",
        examples=["api_key"],
    )
    label: str = Field(
        description="Подпись настройки для интерфейса.",
        examples=["API-ключ"],
    )
    type: SettingType = Field(
        description="Тип поля настройки.",
        examples=["secret"],
    )
    value: Any = Field(
        default=None,
        description="Действующее значение несекретной настройки; для секретов всегда null.",
        examples=["https://serpapi.com"],
    )
    masked: str | None = Field(
        default=None,
        description="Маскированное значение секретной настройки; для несекретных настроек null.",
        examples=["sk-…f3a1"],
    )
    default: Any = Field(
        default=None,
        description="Значение по умолчанию из манифеста модуля.",
        examples=["https://serpapi.com"],
    )
    required: bool = Field(
        description="Нужна ли настройка для работы модуля.",
        examples=[True],
    )
    hint: str | None = Field(
        default=None,
        description="Подсказка по заполнению настройки.",
        examples=["Ключ из личного кабинета SerpAPI"],
    )
    options: list[str] = Field(
        default_factory=list,
        description="Допустимые значения настройки типа select; пустой список для остальных типов.",
        examples=[[]],
    )


class ModuleRead(BaseModel):
    """Модуль провайдера с состоянием, настройками и проверкой подключения."""

    id: str = Field(
        description="Код модуля: serpapi, keysso, semrush или llm.",
        examples=["serpapi"],
    )
    name: str = Field(
        description="Название модуля.",
        examples=["SerpAPI"],
    )
    description: str = Field(
        description="Назначение модуля и его роли в ресерче.",
        examples=["Органическая выдача, подсказки поиска, PAA и похожие запросы."],
    )
    capabilities: list[Capability] = Field(
        description="Роли модуля в пайплайне ресерча.",
        examples=[["serp", "demand"]],
    )
    priority: int = Field(
        description="Приоритет модуля в порядке фолбэка внутри роли; меньшее значение выше.",
        examples=[30],
    )
    enabled: bool = Field(
        description="Включён ли модуль для прогонов.",
        examples=[True],
    )
    configured: bool = Field(
        description="Включён ли модуль и задан ли обязательный ключ.",
        examples=[False],
    )
    state: ModuleState = Field(
        description="Состояние модуля: ok, paused (выключен или на паузе), unconfigured или error.",
        examples=["unconfigured"],
    )
    settings: list[ModuleSettingRead] = Field(
        description="Поля настроек модуля в порядке манифеста; секреты замаскированы.",
    )
    last_check: ServiceCheckRead | None = Field(
        default=None,
        description="Последняя сохранённая проверка подключения; null — проверок не было.",
    )
    cooldown_until: datetime | None = Field(
        default=None,
        description="Конец активной паузы после фатальной ошибки; null — паузы нет.",
        examples=["2026-12-02T09:15:00Z"],
    )


class ModuleListRead(BaseModel):
    """Список модулей провайдеров."""

    items: list[ModuleRead] = Field(
        description="Модули провайдеров в стабильном порядке.",
    )


class ModuleUpdate(BaseModel):
    """Частичное обновление модуля: включение и настройки по манифесту."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool | None = Field(
        default=None,
        description="Включить или выключить модуль; null недопустим, отсутствие поля — не менять.",
        examples=[True],
    )
    settings: dict[str, Any] | None = Field(
        default=None,
        description="Настройки по схеме модуля: ключи api_key, base_url, model, proxy_url. "
        "Секреты только на запись и в ответах маскируются; null сбрасывает значение.",
        examples=[{"api_key": "sk-live-0123456789", "base_url": "https://serpapi.com"}],
    )

    @model_validator(mode="after")
    def _validate_fields(self) -> ModuleUpdate:
        if "enabled" in self.model_fields_set and self.enabled is None:
            message = "Поле enabled не может быть null"
            raise ValueError(message)
        return self


class ModuleTestRead(BaseModel):
    """Итог проверки подключения модуля."""

    status: ModuleCheckStatus = Field(
        description="Итог проверки: ok — подключение работает, warning — настройка не завершена, "
        "error — сервис отклонил запрос или недоступен.",
        examples=["ok"],
    )
    message: str = Field(
        description="Пояснение результата проверки для интерфейса.",
        examples=["Ключ принят"],
    )
    latency_ms: int = Field(
        description="Длительность проверки в миллисекундах.",
        examples=[420],
    )
