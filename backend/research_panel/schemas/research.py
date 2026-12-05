"""Research run request contract."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class ResearchRequest(BaseModel):
    """Запрос на запуск исследования."""

    query_id: int | None = Field(
        default=None,
        description="Идентификатор сохранённого ключевого запроса проекта; null — взять основной запрос.",
        examples=[7],
    )
    query: str | None = Field(
        default=None,
        description="Произвольный текст запроса вместо сохранённого; до 300 символов, пробелы обрезаются.",
        examples=["seo продвижение под ключ"],
    )
    force_refresh: bool = Field(
        default=False,
        description="Игнорировать сохранённые данные источников и запросить их заново.",
        examples=[False],
    )

    @field_validator("query")
    @classmethod
    def _strip_query(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @field_validator("query")
    @classmethod
    def _limit_query(cls, value: str | None) -> str | None:
        if value is not None and len(value) > 300:
            message = "Ключевой запрос длиннее 300 символов"
            raise ValueError(message)
        return value
