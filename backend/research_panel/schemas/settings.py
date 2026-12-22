"""Service and application settings contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

from research_panel.models.app_settings import (
    DEFAULT_COMPETITOR_AUTOADD_THRESHOLD,
    DEFAULT_COMPETITOR_MIN_SOURCES,
    DEFAULT_COMPETITOR_PORTAL_PAGESININDEX,
    DEFAULT_COMPETITOR_PORTAL_VIS,
    DEFAULT_COMPETITOR_SERP_KEYWORDS,
    DEFAULT_PROVIDER_SPEND_LIMITS,
    DEFAULT_PROVIDER_SPEND_RATES,
    DEFAULT_PROVIDER_SPEND_WARN_PERCENT,
)
from research_panel.models.enums import ServiceName
from research_panel.providers.base import CheckCode, extract_domain

ServiceStatus = Literal["ok", "warning", "error"]

MAX_API_KEY_LENGTH = 512
MAX_BASE_URL_LENGTH = 500
MAX_MODEL_LENGTH = 120
PROXY_SCHEMES = frozenset({"http", "https", "socks5", "socks5h"})


class ServiceCheckRead(BaseModel):
    """Результат проверки подключения к сервису."""

    service: ServiceName = Field(
        description="Проверяемый сервис.",
        examples=["serpapi"],
    )
    status: ServiceStatus = Field(
        description="Итог проверки. `ok` — ключ принят и подключение работает. `warning` — настройка "
        "не завершена, но запрос не отклонён: ключ не задан (code=not_configured) или выбранная "
        "модель отсутствует у LLM-сервиса (code=model_not_found). `error` — все остальные неуспехи; "
        "причина приходит в поле code.",
        examples=["ok"],
    )
    code: CheckCode | None = Field(
        default=None,
        description="Машиночитаемая причина неуспеха; null, если ключ принят. `auth_failed` — неверный "
        "или просроченный ключ (у SemRush это HTTP 400 с текстом «ERROR 120/122» либо JSON "
        "«invalid api key»). `quota_exceeded` — исчерпаны лимиты тарифа. `unavailable` — сервис "
        "недоступен: таймаут проверки 20 секунд, HTTP 429 или блокировка Cloudflare (HTTP 403 "
        "«error code: 1010»). `geo_blocked` — SemRush отвечает HTTP 448 из-за блокировки по региону, "
        "нужен proxy_url. `forbidden` — у ключа OpenCode Go нет подписки. `invalid_response` — ответ "
        "сервиса не удалось разобрать. `not_configured` — ключ не задан (приходит со статусом "
        "warning). `model_not_found` — выбранная модель отсутствует у LLM-сервиса (статус warning).",
        examples=["auth_failed"],
    )
    message: str = Field(
        description="Пояснение результата проверки для интерфейса.",
        examples=["Ключ принят, доступно 24 000 запросов"],
    )
    checked_at: datetime = Field(
        description="Момент проверки в UTC.",
        examples=["2026-12-02T09:15:00Z"],
    )
    latency_ms: int = Field(
        description="Длительность проверки в миллисекундах.",
        examples=[420],
    )


class ServiceSettingRead(BaseModel):
    """Публичное представление настроек сервиса; секреты маскируются."""

    service: ServiceName = Field(
        description="Сервис, к которому относятся настройки.",
        examples=["serpapi"],
    )
    title: str = Field(
        description="Отображаемое название сервиса.",
        examples=["SerpAPI"],
    )
    enabled: bool = Field(
        description="Разрешено ли использовать сервис в запусках.",
        examples=[True],
    )
    configured: bool = Field(
        description="Достаточно ли настроек для работы сервиса.",
        examples=[True],
    )
    has_key: bool = Field(
        description="Задан ли ключ сервиса.",
        examples=[True],
    )
    has_key_v4: bool = Field(
        default=False,
        description="Задан ли отдельный ключ SemRush API v4.",
        examples=[False],
    )
    api_key_masked: str | None = Field(
        default=None,
        description="Маскированное значение сохранённого ключа; открытый ключ не возвращается никогда. "
        "null — ключ не задан.",
        examples=["sk-…f3a1"],
    )
    api_key_v4_masked: str | None = Field(
        default=None,
        description="Маскированное значение сохранённого ключа SemRush v4; открытый ключ не возвращается. "
        "null — ключ не задан.",
        examples=["v4s…f3a1"],
    )
    api_version: str = Field(
        default="auto",
        description="Выбранная версия API SemRush: `auto`, `v4` или `v3`.",
        examples=["auto"],
    )
    base_url: str = Field(
        description="Действующий базовый URL сервиса.",
        examples=["https://serpapi.com"],
    )
    default_base_url: str = Field(
        description="Базовый URL сервиса по умолчанию.",
        examples=["https://serpapi.com"],
    )
    model: str | None = Field(
        default=None,
        description="Выбранная модель LLM; null для сервисов без моделей.",
        examples=["deepseek-v4.1-flash"],
    )
    default_model: str | None = Field(
        default=None,
        description="Модель LLM по умолчанию; null для сервисов без моделей.",
        examples=["deepseek-v4.1-flash"],
    )
    has_proxy: bool = Field(
        default=False,
        description="Задан ли прокси для запросов к сервису.",
        examples=[False],
    )
    proxy_url_masked: str | None = Field(
        default=None,
        description="Маскированное значение прокси; логин и пароль не раскрываются. null — прокси не задан.",
        examples=["http://…:8080"],
    )
    warning: str | None = Field(
        default=None,
        description="Предупреждение о настройке сервиса, например о недоступности из текущего региона.",
        examples=["Ключ не расшифровывается — введите заново"],
    )
    last_check: ServiceCheckRead | None = Field(
        default=None,
        description="Последняя сохранённая проверка подключения; null — проверок не было.",
    )
    updated_at: datetime | None = Field(
        default=None,
        description="Момент последнего сохранения настроек в UTC; null — настройки не сохранялись.",
        examples=["2026-12-02T09:15:00Z"],
    )


class ServiceSettingUpdate(BaseModel):
    """Частичное обновление настроек сервиса."""

    model_config = ConfigDict(extra="forbid")

    api_key: SecretStr | None = Field(
        default=None,
        description="Новый ключ сервиса в открытом виде: сохраняется в зашифрованном виде и в ответах "
        "маскируется. null — ключ не менять.",
        examples=["sk-live-0123456789"],
    )
    api_key_v4: SecretStr | None = Field(
        default=None,
        description="Новый ключ SemRush API v4: сохраняется зашифрованным и маскируется. "
        "null — очистить ключ v4, отсутствие поля — не менять.",
        examples=["v4-live-0123456789"],
    )
    api_version: str | None = Field(
        default=None,
        description="Версия API SemRush: `auto`, `v4` или `v3`; null — вернуть `auto`.",
        examples=["auto"],
    )
    clear_api_key: bool = Field(
        default=False,
        description="Удалить сохранённый ключ; нельзя сочетать с api_key.",
        examples=[False],
    )
    base_url: str | None = Field(
        default=None,
        description="Новый базовый URL сервиса; null — не менять. Хвостовые слэши обрезаются.",
        examples=["https://serpapi.com"],
    )
    model: str | None = Field(
        default=None,
        description="Новая модель LLM; доступна только для сервиса llm, для остальных отклоняется.",
        examples=["deepseek-v4.1-flash"],
    )
    proxy_url: SecretStr | None = Field(
        default=None,
        description="Прокси для запросов к сервису: сохраняется в зашифрованном виде и в ответах "
        "маскируется. null — не менять.",
        examples=["http://user:pass@proxy.local:8080"],
    )
    enabled: bool | None = Field(
        default=None,
        description="Включить или выключить сервис; null недопустим, отсутствие поля — не менять.",
        examples=[True],
    )

    @field_validator("api_key")
    @classmethod
    def _normalize_api_key(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        secret = value.get_secret_value().strip()
        if not secret:
            return None
        if len(secret) > MAX_API_KEY_LENGTH:
            message = f"Ключ длиннее {MAX_API_KEY_LENGTH} символов"
            raise ValueError(message)
        return SecretStr(secret)

    @field_validator("api_key_v4")
    @classmethod
    def _normalize_api_key_v4(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        secret = value.get_secret_value().strip()
        if not secret:
            return None
        if len(secret) > MAX_API_KEY_LENGTH:
            message = f"Ключ длиннее {MAX_API_KEY_LENGTH} символов"
            raise ValueError(message)
        return SecretStr(secret)

    @field_validator("api_version")
    @classmethod
    def _normalize_api_version(cls, value: str | None) -> str | None:
        if value is None:
            return None
        text = value.strip().casefold()
        if text not in {"auto", "v4", "v3"}:
            message = "Версия API должна быть одной из: auto, v4, v3"
            raise ValueError(message)
        return text

    @field_validator("base_url")
    @classmethod
    def _normalize_base_url(cls, value: str | None) -> str | None:
        return normalize_base_url(value)

    @field_validator("model")
    @classmethod
    def _normalize_model(cls, value: str | None) -> str | None:
        return normalize_model(value)

    @field_validator("proxy_url")
    @classmethod
    def _normalize_proxy_url(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        return normalize_proxy_url(value)

    @model_validator(mode="after")
    def _validate_fields(self) -> ServiceSettingUpdate:
        if self.api_key is not None and self.clear_api_key:
            message = "Нельзя одновременно передать api_key и clear_api_key"
            raise ValueError(message)
        if "enabled" in self.model_fields_set and self.enabled is None:
            message = "Поле enabled не может быть null"
            raise ValueError(message)
        return self


class ServiceCheckRequest(BaseModel):
    """Несохранённые переопределения для проверки подключения."""

    model_config = ConfigDict(extra="forbid")

    api_key: SecretStr | None = Field(
        default=None,
        description="Ключ для проверки вместо сохранённого; на диск не попадает и в ответах не возвращается.",
        examples=["sk-live-0123456789"],
    )
    api_key_v4: SecretStr | None = Field(
        default=None,
        description="Ключ SemRush v4 для проверки вместо сохранённого; в ответах не возвращается.",
        examples=["v4-live-0123456789"],
    )
    api_version: str | None = Field(
        default=None,
        description="Версия API SemRush для проверки: `auto`, `v4` или `v3`.",
        examples=["v4"],
    )
    base_url: str | None = Field(
        default=None,
        description="Базовый URL для проверки вместо сохранённого.",
        examples=["https://serpapi.com"],
    )
    model: str | None = Field(
        default=None,
        description="Модель LLM для проверки вместо сохранённой.",
        examples=["deepseek-v4.1-flash"],
    )
    proxy_url: SecretStr | None = Field(
        default=None,
        description="Прокси для проверки вместо сохранённого; значение не возвращается в ответах.",
        examples=["http://user:pass@proxy.local:8080"],
    )

    @field_validator("api_key")
    @classmethod
    def _normalize_api_key(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        secret = value.get_secret_value().strip()
        if not secret:
            return None
        if len(secret) > MAX_API_KEY_LENGTH:
            message = f"Ключ длиннее {MAX_API_KEY_LENGTH} символов"
            raise ValueError(message)
        return SecretStr(secret)

    @field_validator("api_key_v4")
    @classmethod
    def _normalize_api_key_v4(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        secret = value.get_secret_value().strip()
        if not secret:
            return None
        if len(secret) > MAX_API_KEY_LENGTH:
            message = f"Ключ длиннее {MAX_API_KEY_LENGTH} символов"
            raise ValueError(message)
        return SecretStr(secret)

    @field_validator("api_version")
    @classmethod
    def _normalize_api_version(cls, value: str | None) -> str | None:
        if value is None:
            return None
        text = value.strip().casefold()
        if text not in {"auto", "v4", "v3"}:
            message = "Версия API должна быть одной из: auto, v4, v3"
            raise ValueError(message)
        return text

    @field_validator("base_url")
    @classmethod
    def _normalize_base_url(cls, value: str | None) -> str | None:
        return normalize_base_url(value)

    @field_validator("model")
    @classmethod
    def _normalize_model(cls, value: str | None) -> str | None:
        return normalize_model(value)

    @field_validator("proxy_url")
    @classmethod
    def _normalize_proxy_url(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        return normalize_proxy_url(value)


class LlmModelRead(BaseModel):
    """Модель, которую предлагает настроенный LLM-сервис."""

    id: str = Field(
        description="Идентификатор модели для поля model в запросах.",
        examples=["deepseek-v4.1-flash"],
    )
    name: str = Field(
        description="Человекочитаемое название модели.",
        examples=["DeepSeek V4.1 Flash"],
    )


class AppSettingsRead(BaseModel):
    """Настройки уровня приложения."""

    retention_days: int = Field(
        description="Срок хранения снимков и запусков в днях, от 1 до 3650; по умолчанию 365.",
        examples=[365],
    )
    has_pages_proxy: bool = Field(
        default=False,
        description="Задан ли прокси для загрузки страниц конкурентов.",
        examples=[False],
    )
    pages_proxy_url_masked: str | None = Field(
        default=None,
        description="Маскированное значение прокси для загрузки страниц; логин и пароль не раскрываются. "
        "null — прокси не задан.",
        examples=["http://…:8080"],
    )
    competitor_exclude_domains: list[str] = Field(
        default_factory=list,
        description="Домены и их поддомены, исключаемые из автоматического поиска конкурентов.",
        examples=[["vk.com", "youtube.com"]],
    )
    competitor_autoadd_threshold: float = Field(
        default=DEFAULT_COMPETITOR_AUTOADD_THRESHOLD,
        description="Минимальный score кандидата для автоматического добавления, от 0 до 1.",
        examples=[0.5],
    )
    competitor_serp_keywords: int = Field(
        default=DEFAULT_COMPETITOR_SERP_KEYWORDS,
        description="Сколько ключевых запросов проекта брать для SERP-сигнала.",
        examples=[20],
    )
    competitor_min_sources: int = Field(
        default=DEFAULT_COMPETITOR_MIN_SOURCES,
        description="Сколько независимых источников должно подтвердить кандидата для авто-добавления.",
        examples=[2],
    )
    competitor_portal_pagesinindex: int = Field(
        default=DEFAULT_COMPETITOR_PORTAL_PAGESININDEX,
        description="Порог pagesinindex, выше которого кандидат считается порталом.",
        examples=[100000],
    )
    competitor_portal_vis: int = Field(
        default=DEFAULT_COMPETITOR_PORTAL_VIS,
        description="Порог vis, выше которого кандидат считается порталом.",
        examples=[50000],
    )
    provider_spend_limits: dict[str, float] = Field(
        default_factory=lambda: dict(DEFAULT_PROVIDER_SPEND_LIMITS),
        description="Месячные лимиты кредитов по сервисам; отсутствующий сервис — без лимита.",
        examples=[{"serpapi": 5000, "keysso": 5000}],
    )
    provider_spend_rates: dict[str, dict[str, float]] = Field(
        default_factory=lambda: {key: dict(value) for key, value in DEFAULT_PROVIDER_SPEND_RATES.items()},
        description="Действующие ставки кредитов по сервисам и операциям.",
    )
    provider_spend_warn_percent: int = Field(
        default=DEFAULT_PROVIDER_SPEND_WARN_PERCENT,
        description="Порог предупреждения о расходах в процентах от лимита.",
        examples=[80],
    )
    timezone: str = Field(
        description="Часовой пояс, в котором считаются расписания.",
        examples=["Europe/Moscow"],
    )
    monitoring_schedule: str = Field(
        description="Расписание планового мониторинга в формате cron.",
        examples=["0 6 * * *"],
    )
    updated_at: datetime | None = Field(
        default=None,
        description="Момент последнего сохранения настроек в UTC; null — настройки не сохранялись.",
        examples=["2026-12-02T09:15:00Z"],
    )


class AppSettingsUpdate(BaseModel):
    """Частичное обновление настроек приложения."""

    model_config = ConfigDict(extra="forbid")

    retention_days: int | None = Field(
        default=None,
        ge=1,
        le=3650,
        description="Новый срок хранения данных в днях, от 1 до 3650; по умолчанию 365; "
        "null недопустим, отсутствие поля — не менять.",
        examples=[365],
    )
    pages_proxy_url: SecretStr | None = Field(
        default=None,
        description="Новый прокси для загрузки страниц: сохраняется в зашифрованном виде и в ответах "
        "маскируется. null — не менять.",
        examples=["http://user:pass@proxy.local:8080"],
    )
    competitor_exclude_domains: list[str] | None = Field(
        default=None,
        description="Новый список исключаемых доменов; null — не менять, [] — очистить.",
        examples=[["vk.com", "youtube.com"]],
    )
    competitor_autoadd_threshold: float | None = Field(
        default=None,
        ge=0,
        le=1,
        description="Новый порог авто-добавления от 0 до 1; null — не менять.",
        examples=[0.5],
    )
    competitor_serp_keywords: int | None = Field(
        default=None,
        ge=1,
        le=200,
        description="Сколько ключей брать для SERP-сигнала; null — не менять.",
        examples=[20],
    )
    competitor_min_sources: int | None = Field(
        default=None,
        ge=1,
        le=3,
        description="Минимум независимых источников для авто-добавления; null — не менять.",
        examples=[2],
    )
    competitor_portal_pagesinindex: int | None = Field(
        default=None,
        ge=0,
        description="Порог pagesinindex для эвристики порталов; null — не менять.",
        examples=[100000],
    )
    provider_spend_limits: dict[str, float] | None = Field(
        default=None,
        description="Новые месячные лимиты по сервисам; null — не менять, пустой объект — без лимитов.",
        examples=[{"serpapi": 5000}],
    )
    provider_spend_rates: dict[str, dict[str, float]] | None = Field(
        default=None,
        description="Переопределения ставок кредитов поверх defaults; null — не менять.",
    )
    provider_spend_warn_percent: int | None = Field(
        default=None,
        ge=1,
        le=99,
        description="Новый порог предупреждения 1..99%; null — не менять.",
        examples=[80],
    )
    competitor_portal_vis: int | None = Field(
        default=None,
        ge=0,
        description="Порог vis для эвристики порталов; null — не менять.",
        examples=[50000],
    )

    @field_validator("pages_proxy_url")
    @classmethod
    def _normalize_proxy_url(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        return normalize_proxy_url(value)

    @field_validator("competitor_exclude_domains")
    @classmethod
    def _normalize_exclude_domains(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        normalized: list[str] = []
        for item in value:
            raw = item.strip()
            domain = extract_domain(raw if "://" in raw else f"//{raw}")
            if not domain:
                message = "Некорректный домен в списке исключений"
                raise ValueError(message)
            if domain not in normalized:
                normalized.append(domain)
        return normalized

    @field_validator("provider_spend_limits", "provider_spend_rates")
    @classmethod
    def _validate_spend_values(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        if value is None:
            return None
        for name, amount in value.items():
            if name not in {"serpapi", "keysso", "semrush", "llm"}:
                message = f"Неизвестный сервис в настройках расходов: {name}"
                raise ValueError(message)
            if isinstance(amount, dict):
                for operation, rate in amount.items():
                    if float(rate) < 0:
                        message = f"Ставка не может быть отрицательной: {operation}"
                        raise ValueError(message)
            elif float(amount) < 0:
                message = f"Лимит не может быть отрицательным: {name}"
                raise ValueError(message)
        return value

    @model_validator(mode="after")
    def _validate_fields(self) -> AppSettingsUpdate:
        if "retention_days" in self.model_fields_set and self.retention_days is None:
            message = "Поле retention_days не может быть null"
            raise ValueError(message)
        return self


def normalize_base_url(value: str | None) -> str | None:
    """Validate a base URL and strip trailing slashes."""
    if value is None:
        return None
    candidate = value.strip()
    if not candidate:
        return None
    if len(candidate) > MAX_BASE_URL_LENGTH:
        message = f"URL длиннее {MAX_BASE_URL_LENGTH} символов"
        raise ValueError(message)
    parts = urlsplit(candidate)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        message = "Нужен абсолютный URL http(s)"
        raise ValueError(message)
    normalized = candidate.rstrip("/")
    if not normalized:
        message = "Нужен абсолютный URL http(s)"
        raise ValueError(message)
    return normalized


def normalize_model(value: str | None) -> str | None:
    """Validate a model name."""
    if value is None:
        return None
    candidate = value.strip()
    if not candidate:
        return None
    if len(candidate) > MAX_MODEL_LENGTH:
        message = f"Название модели длиннее {MAX_MODEL_LENGTH} символов"
        raise ValueError(message)
    return candidate


def normalize_proxy_url(value: SecretStr) -> SecretStr | None:
    """Validate a proxy URL and return it as a secret."""
    candidate = value.get_secret_value().strip()
    if not candidate:
        return None
    parts = urlsplit(candidate)
    if parts.scheme not in PROXY_SCHEMES or not parts.netloc:
        message = "Прокси должен быть URL со схемой http, https, socks5 или socks5h"
        raise ValueError(message)
    return SecretStr(candidate)
