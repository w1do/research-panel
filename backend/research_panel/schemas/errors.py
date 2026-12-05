"""Unified error envelope contracts."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ErrorDetail(BaseModel):
    """Тело ошибки: код, сообщение и дополнительные сведения."""

    code: str = Field(
        description="Машиночитаемый код ошибки; совпадает с кодом доменного исключения.",
        examples=["not_found"],
    )
    message: str = Field(
        description="Сообщение об ошибке для показа пользователю.",
        examples=["Проект не найден"],
    )
    details: Any = Field(
        default=None,
        description="Дополнительные сведения об ошибке; структура зависит от кода и может быть null.",
        examples=[{"run_id": 42}],
    )


class ErrorEnvelope(BaseModel):
    """Конверт ошибки — единственная форма неуспешного ответа API."""

    error: ErrorDetail = Field(description="Описание ошибки.")


class ValidationIssue(BaseModel):
    """Одно отклонённое поле запроса."""

    field: str = Field(
        description="Путь до поля запроса, сегменты через точку.",
        examples=["body.queries.0"],
    )
    message: str = Field(
        description="Причина, по которой значение отклонено.",
        examples=["Field required"],
    )


class ValidationErrorDetail(BaseModel):
    """Тело ошибки валидации запроса."""

    code: str = Field(
        description="Код ошибки; для отклонённой валидации всегда validation_failed.",
        examples=["validation_failed"],
    )
    message: str = Field(
        description="Общее сообщение об ошибке валидации.",
        examples=["Некорректные данные запроса"],
    )
    details: list[ValidationIssue] | None = Field(
        default=None,
        description="Список отклонённых полей запроса.",
    )


class ValidationErrorEnvelope(BaseModel):
    """Конверт ошибки валидации запроса."""

    error: ValidationErrorDetail = Field(description="Описание ошибки валидации.")
