"""Key query contracts."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator


class QueryRead(BaseModel):
    """Ключевой запрос проекта."""

    model_config = ConfigDict(from_attributes=True)

    id: int = Field(
        description="Идентификатор ключевого запроса.",
        examples=[7],
    )
    text: str = Field(
        description="Текст поисковой фразы.",
        examples=["seo продвижение"],
    )
    position: int = Field(
        description="Порядок запроса внутри проекта; 0 — порядок не задан.",
        examples=[1],
    )
    is_main: bool = Field(
        description="Признак основного запроса: по нему строятся рекомендация и карточка проекта.",
        examples=[True],
    )


class QueryBulkCreate(BaseModel):
    """Пакетный ввод ключевых запросов списком или строкой."""

    queries: list[str] | str = Field(
        description=(
            "Ключевые запросы: массив строк или одна строка с разделителями — запятыми "
            "и переводами строк. Пустые элементы и повторы отбрасываются."
        ),
        examples=[["seo продвижение", "seo аудит"]],
    )


class QueryBulkResult(BaseModel):
    """Итог пакетного добавления ключевых запросов."""

    added: list[QueryRead] = Field(
        description="Добавленные ключевые запросы",
        examples=[[{"id": 7, "text": "seo аудит", "position": 2, "is_main": False}]],
    )
    duplicates: list[str] = Field(
        description="Пропущенные дубли, включая уже существующие",
        examples=[["seo продвижение"]],
    )
    total: int = Field(
        description="Всего ключевых запросов на проекте после операции",
        examples=[3],
    )


class QueryUpdate(BaseModel):
    """Частичное обновление ключевого запроса."""

    text: str | None = Field(
        default=None,
        max_length=300,
        description="Новый текст запроса; null — не менять. Пробелы по краям обрезаются.",
        examples=["seo аудит сайта"],
    )
    is_main: bool | None = Field(
        default=None,
        description="Сделать запрос основным (true) или снять признак (false); null — не менять.",
        examples=[True],
    )

    @field_validator("text")
    @classmethod
    def _strip_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            message = "Ключевой запрос не может быть пустым"
            raise ValueError(message)
        return stripped
