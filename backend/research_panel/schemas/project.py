"""Project workspace contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from research_panel.models.enums import Device, SearchEngine, SerpType
from research_panel.schemas.query import QueryRead
from research_panel.schemas.run import RunSummary


class ProjectCreate(BaseModel):
    """Данные для создания проекта."""

    name: str = Field(
        min_length=1,
        max_length=200,
        description="Название проекта; уникально в пределах инсталляции.",
        examples=["Продвижение агентства"],
    )
    description: str = Field(
        default="",
        description="Свободное описание проекта.",
        examples=["Продвижение услуг SEO-агентства в Москве"],
    )
    queries: list[str] | str = Field(
        description=(
            "Ключевые запросы проекта: массив строк или одна строка с разделителями — запятыми "
            "и переводами строк. Минимум один запрос обязателен."
        ),
        examples=[["seo продвижение", "seo аудит"]],
    )
    region: str | None = Field(
        default=None,
        max_length=120,
        description="Регион поиска в свободной форме; null — регион не задан.",
        examples=["Москва"],
    )
    city: str | None = Field(
        default=None,
        max_length=120,
        description="Город поиска для уточнения географии; null — не задан.",
        examples=["Москва"],
    )
    language: str = Field(
        default="ru",
        max_length=8,
        description="Код языка выдачи.",
        examples=["ru"],
    )
    serp_type: SerpType = Field(
        default=SerpType.ORGANIC,
        description="Тип страницы результатов поиска.",
        examples=["organic"],
    )
    search_engine: SearchEngine = Field(
        default=SearchEngine.GOOGLE,
        description="Поисковая система, по которой снимается выдача.",
        examples=["google"],
    )
    device: Device = Field(
        default=Device.DESKTOP,
        description="Профиль устройства для съёма выдачи.",
        examples=["desktop"],
    )
    competitor_criteria: str | None = Field(
        default=None,
        description="Текстовые критерии отбора конкурентов для LLM; null — не заданы.",
        examples=["агентства с блогом и кейсами"],
    )
    site_url: str | None = Field(
        default=None,
        max_length=2048,
        description="Ссылка на продвигаемый сайт; из неё вычисляется домен для отметки своих позиций.",
        examples=["https://example.ru"],
    )
    extra_features: dict[str, Any] = Field(
        default_factory=dict,
        description="Произвольные признаки проекта, участвующие в отборе конкурентов.",
        examples=[{"has_blog": True}],
    )
    main_query: str | None = Field(
        default=None,
        description="Текст основного запроса; должен входить в queries.",
        examples=["seo продвижение"],
    )
    monitoring_enabled: bool = Field(
        default=False,
        description="Включить плановый мониторинг позиций сразу при создании.",
        examples=[False],
    )

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            message = "Название проекта обязательно"
            raise ValueError(message)
        return stripped

    @field_validator("region", "city", "competitor_criteria")
    @classmethod
    def _strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


class ProjectUpdate(BaseModel):
    """Частичное обновление параметров поиска проекта."""

    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
        description="Новое название проекта; null — не менять.",
        examples=["Продвижение агентства 2027"],
    )
    description: str | None = Field(
        default=None,
        description="Новое описание проекта; null — не менять.",
        examples=["Продвижение услуг SEO-агентства"],
    )
    region: str | None = Field(
        default=None,
        max_length=120,
        description="Новый регион поиска; null — не менять.",
        examples=["Санкт-Петербург"],
    )
    city: str | None = Field(
        default=None,
        max_length=120,
        description="Новый город поиска; null — не менять.",
        examples=["Санкт-Петербург"],
    )
    language: str | None = Field(
        default=None,
        max_length=8,
        description="Новый код языка выдачи; null — не менять.",
        examples=["ru"],
    )
    serp_type: SerpType | None = Field(
        default=None,
        description="Новый тип страницы результатов; null — не менять.",
        examples=["organic"],
    )
    search_engine: SearchEngine | None = Field(
        default=None,
        description="Новая поисковая система; null — не менять.",
        examples=["yandex"],
    )
    device: Device | None = Field(
        default=None,
        description="Новый профиль устройства; null — не менять.",
        examples=["mobile"],
    )
    competitor_criteria: str | None = Field(
        default=None,
        description="Новые критерии отбора конкурентов; null — не менять.",
        examples=["агентства с кейсами"],
    )
    site_url: str | None = Field(
        default=None,
        max_length=2048,
        description="Новая ссылка на продвигаемый сайт; null — не менять.",
        examples=["https://example.ru"],
    )
    extra_features: dict[str, Any] | None = Field(
        default=None,
        description="Новый набор признаков проекта; null — не менять.",
        examples=[{"has_blog": True}],
    )
    monitoring_enabled: bool | None = Field(
        default=None,
        description="Включить или выключить плановый мониторинг; null — не менять.",
        examples=[True],
    )

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            message = "Название проекта обязательно"
            raise ValueError(message)
        return stripped


class ProjectRead(BaseModel):
    """Карточка проекта с параметрами поиска и признаками готовности."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(
        description="Идентификатор проекта.",
        examples=[1],
    )
    name: str = Field(
        description="Название проекта.",
        examples=["Продвижение агентства"],
    )
    description: str = Field(
        description="Описание проекта.",
        examples=["Продвижение услуг SEO-агентства в Москве"],
    )
    region: str | None = Field(
        description="Регион поиска; null — не задан.",
        examples=["Москва"],
    )
    city: str | None = Field(
        description="Город поиска; null — не задан.",
        examples=["Москва"],
    )
    language: str = Field(
        description="Код языка выдачи.",
        examples=["ru"],
    )
    serp_type: SerpType = Field(
        description="Тип страницы результатов поиска.",
        examples=["organic"],
    )
    search_engine: SearchEngine = Field(
        description="Поисковая система проекта.",
        examples=["google"],
    )
    device: Device = Field(
        description="Профиль устройства для съёма выдачи.",
        examples=["desktop"],
    )
    competitor_criteria: str | None = Field(
        description="Критерии отбора конкурентов; null — не заданы.",
        examples=["агентства с блогом и кейсами"],
    )
    site_url: str | None = Field(
        description="Ссылка на продвигаемый сайт; null — не задана.",
        examples=["https://example.ru"],
    )
    site_domain: str | None = Field(
        description="Домен продвигаемого сайта, вычисленный из site_url; null — не задан.",
        examples=["example.ru"],
    )
    extra_features: dict[str, Any] = Field(
        description="Признаки проекта, участвующие в отборе конкурентов.",
        examples=[{"has_blog": True}],
    )
    main_query_id: int | None = Field(
        description="Идентификатор основного запроса проекта; null — основной не выбран.",
        examples=[7],
    )
    monitoring_enabled: bool = Field(
        description="Включён ли плановый мониторинг позиций.",
        examples=[False],
    )
    created_at: datetime = Field(
        description="Момент создания проекта в UTC.",
        examples=["2026-12-01T09:15:00Z"],
    )
    updated_at: datetime = Field(
        description="Момент последнего изменения проекта в UTC.",
        examples=["2026-12-02T11:30:00Z"],
    )
    queries: list[QueryRead] = Field(
        description="Ключевые запросы проекта в порядке position.",
        examples=[[{"id": 7, "text": "seo аудит", "position": 1, "is_main": True}]],
    )
    last_run: RunSummary | None = Field(
        default=None,
        description="Последний запуск проекта; null — запусков не было.",
    )
    competitors_count: int = Field(
        default=0,
        description="Всего конкурентов проекта, включая ссылки с ошибкой валидации.",
        examples=[12],
    )
    competitors_ready: bool = Field(
        default=False,
        description=(
            "Достаточно ли валидных конкурентов для полного анализа: не меньше 10; больше 30 добавить нельзя."
        ),
        examples=[True],
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="Предупреждения о неполной настройке проекта.",
        examples=[
            [
                "Меньше 10 конкурентов — анализ будет неполным; рекомендуется 10–30",
                "Мониторинг включён, но ни один источник данных не настроен",
            ]
        ],
    )
