"""Automatic competitor discovery contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from research_panel.models.enums import CandidateStatus, DiscoveryStatus


class CompetitorCandidateRead(BaseModel):
    """Кандидат в конкуренты, найденный автоматически."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Идентификатор кандидата.", examples=[12])
    project_id: int = Field(description="Идентификатор проекта.", examples=[1])
    discovery_id: int = Field(description="Идентификатор запуска поиска.", examples=[4])
    domain: str = Field(description="Домен кандидата.", examples=["competitor.ru"])
    url: str = Field(description="Нормализованный URL.", examples=["https://competitor.ru/"])
    best_url: str | None = Field(
        default=None,
        description="Лучшая страница из нашей выдачи; null — в SERP не найдена.",
        examples=["https://competitor.ru/services"],
    )
    score: float | None = Field(default=None, description="Оценка кандидата от 0 до 1.", examples=[0.72])
    sources: list[str] = Field(
        default_factory=list,
        description="Независимые источники: serp, keysso, semrush.",
        examples=[["serp", "keysso"]],
    )
    signals: dict[str, Any] = Field(
        default_factory=dict,
        description="Сырые сигналы: частота SERP, средняя позиция, тематичность и метрики провайдеров.",
    )
    reason: str = Field(
        description="Человекочитаемое объяснение на русском.", examples=["В топе SERP по 4 запросам"]
    )
    status: CandidateStatus = Field(description="Статус кандидата.", examples=["pending"])
    created_at: datetime = Field(description="Момент создания кандидата в UTC.")


class CompetitorCalibrationRead(BaseModel):
    """Веса и порог, подобранные по истории проекта."""

    weights: dict[str, float] = Field(
        description="Веса сигналов: serp_frequency, theme, common_keywords, position.",
        examples=[{"serp_frequency": 0.45, "theme": 0.25, "common_keywords": 0.15, "position": 0.15}],
    )
    threshold: float = Field(description="Порог авто-добавления после калибровки.", examples=[0.5])
    n_pos: int = Field(description="Сколько принятых кандидатов в истории.", examples=[4])
    n_neg: int = Field(description="Сколько отклонённых кандидатов в истории.", examples=[5])
    active: bool = Field(description="Достаточно ли истории для калибровки.", examples=[True])


class CompetitorDiscoveryRead(BaseModel):
    """Запуск автоматического поиска конкурентов."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(description="Идентификатор запуска.", examples=[4])
    project_id: int = Field(description="Идентификатор проекта.", examples=[1])
    status: DiscoveryStatus = Field(description="Статус запуска.", examples=["success"])
    error: str | None = Field(default=None, description="Ошибка запуска; null при успехе.")
    source_statuses: dict[str, Any] = Field(
        default_factory=dict,
        description="Статусы источников: serpapi, keysso, semrush.",
    )
    stats: dict[str, Any] = Field(default_factory=dict, description="Счётчики кандидатов и добавлений.")
    calibration: CompetitorCalibrationRead | None = Field(
        default=None,
        description="Калибровка, применённая к запуску; null — старая запись без калибровки.",
    )
    created_at: datetime = Field(description="Момент создания запуска в UTC.")
    started_at: datetime | None = Field(default=None, description="Начало выполнения в UTC.")
    finished_at: datetime | None = Field(default=None, description="Завершение выполнения в UTC.")


class CompetitorDiscoveryDetail(CompetitorDiscoveryRead):
    """Запуск поиска вместе с его кандидатами."""

    candidates: list[CompetitorCandidateRead] = Field(
        default_factory=list,
        description="Кандидаты запуска от лучшего score к худшему.",
    )


class CandidateIdsRequest(BaseModel):
    """Идентификаторы кандидатов для принятия или отклонения."""

    candidate_ids: list[int] = Field(
        min_length=1,
        description="Идентификаторы кандидатов проекта.",
        examples=[[12, 13]],
    )


class CandidateRejectResult(BaseModel):
    """Итог отклонения кандидатов."""

    rejected: int = Field(description="Сколько кандидатов отклонено.", examples=[2])
