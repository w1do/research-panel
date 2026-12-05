"""Provider spend API contracts."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class SpendBreakdown(BaseModel):
    """One project or operation bucket."""

    project_id: int | None = Field(
        default=None,
        description="ID проекта; null — вызов вне проекта.",
    )
    operation: str | None = Field(
        default=None,
        description="Операция провайдера; null в разбивке по проектам.",
    )
    requests: int = Field(description="Количество запросов.")
    credits: float = Field(description="Оценка потраченных кредитов.")
    limit: float | None = Field(default=None, description="Проектный лимит кредитов; null — без лимита.")
    percent: float | None = Field(default=None, description="Процент использования проектного лимита.")
    state: Literal["ok", "warning", "blocked", "unlimited"] | None = Field(
        default=None,
        description="Состояние проектного лимита; null для разбивки по операциям.",
    )


class ProviderSpendRead(BaseModel):
    """Spend of one provider for a month."""

    provider: str = Field(description="Код сервиса.")
    requests: int = Field(description="Запросы за период.")
    credits: float = Field(description="Кредиты за период.")
    limit: float | None = Field(default=None, description="Лимит кредитов; null — без лимита.")
    percent: float | None = Field(default=None, description="Процент использования лимита.")
    state: Literal["ok", "warning", "blocked", "unlimited"] = Field(description="Состояние лимита.")
    by_project: list[SpendBreakdown] = Field(default_factory=list, description="Разбивка по проектам.")
    by_operation: list[SpendBreakdown] = Field(default_factory=list, description="Разбивка по операциям.")


class SpendRead(BaseModel):
    """Monthly provider spend summary."""

    period: str = Field(description="Период YYYY-MM в UTC.")
    warn_percent: int = Field(description="Порог предупреждения в процентах.")
    providers: list[ProviderSpendRead] = Field(description="Расходы по провайдерам.")
