"""Competitor registry contracts."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from research_panel.models.enums import CompetitorSource


class CompetitorRead(BaseModel):
    """Конкурент проекта."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(
        description="Идентификатор конкурента.",
        examples=[3],
    )
    url: str = Field(
        description="Ссылка на сайт конкурента в том виде, в каком её сохранили.",
        examples=["https://competitor.ru"],
    )
    domain: str = Field(
        description="Домен, выделенный из ссылки; пустая строка, если разобрать не удалось.",
        examples=["competitor.ru"],
    )
    is_valid: bool = Field(
        description="Прошла ли ссылка проверку при добавлении.",
        examples=[True],
    )
    error: str | None = Field(
        description="Причина, по которой ссылка помечена невалидной; null для корректных ссылок.",
        examples=["Некорректный URL"],
    )
    source: CompetitorSource = Field(
        description="Как конкурент попал в проект: вручную, из выдачи или автоматическим отбором.",
        examples=["manual"],
    )
    score: float | None = Field(
        default=None,
        description="Оценка автоматического отбора от 0 до 1; null для ручных конкурентов.",
        examples=[0.72],
    )
    best_url: str | None = Field(
        default=None,
        description="Лучшая страница конкурента из нашей выдачи; null — не найдена.",
        examples=["https://competitor.ru/services"],
    )
    discovered_at: datetime | None = Field(
        default=None,
        description="Момент последнего автоматического обнаружения; null для ручных конкурентов.",
        examples=["2026-12-05T09:00:00Z"],
    )
    created_at: datetime = Field(
        description="Момент добавления конкурента в UTC.",
        examples=["2026-12-01T09:15:00Z"],
    )


class CompetitorBulkCreate(BaseModel):
    """Пакетный ввод конкурентов списком или строкой."""

    urls: list[str] | str = Field(
        description=(
            "Ссылки на сайты конкурентов: массив строк или одна строка с разделителями — "
            "запятыми и переводами строк."
        ),
        examples=[["https://competitor.ru", "competitor-two.ru"]],
    )


class CompetitorInvalid(BaseModel):
    """Отклонённая ссылка конкурента с причиной."""

    url: str = Field(
        description="Ссылка, которую не удалось принять.",
        examples=["not a url"],
    )
    error: str = Field(
        description="Причина отказа.",
        examples=["Некорректный URL"],
    )


class CompetitorBulkResult(BaseModel):
    """Итог пакетного добавления конкурентов."""

    added: list[CompetitorRead] = Field(
        description="Сохранённые конкуренты, включая помеченные is_valid=false",
        examples=[[{"id": 3, "url": "https://competitor.ru", "domain": "competitor.ru"}]],
    )
    invalid: list[CompetitorInvalid] = Field(
        description="Ссылки, сохранённые с ошибкой валидации",
        examples=[[{"url": "not a url", "error": "Некорректный URL"}]],
    )
    duplicates: list[str] = Field(
        description="Ссылки, пропущенные как дубли",
        examples=[["https://competitor.ru"]],
    )
    total: int = Field(
        description="Всего конкурентов на проекте после операции",
        examples=[4],
    )
