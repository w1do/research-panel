"""Unified error envelope for the API."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from research_panel.core.exceptions import DomainError
from research_panel.schemas.errors import ErrorEnvelope, ValidationErrorEnvelope

ResponseSpec = dict[str, Any]

UNAUTHORIZED_RESPONSE: ResponseSpec = {
    "model": ErrorEnvelope,
    "description": "Заголовок Authorization отсутствует, токен недействителен или просрочен.",
}
NOT_FOUND_RESPONSE: ResponseSpec = {
    "model": ErrorEnvelope,
    "description": "Запрошенный объект не существует или недоступен.",
}
CONFLICT_RESPONSE: ResponseSpec = {
    "model": ErrorEnvelope,
    "description": "Запрос конфликтует с текущим состоянием: запуск уже идёт или снимок отсутствует.",
}
VALIDATION_RESPONSE: ResponseSpec = {
    "model": ValidationErrorEnvelope,
    "description": "Данные запроса не прошли проверку или нарушено доменное правило.",
}
UPSTREAM_RESPONSE: ResponseSpec = {
    "model": ErrorEnvelope,
    "description": "Внешний сервис не ответил или ответил ошибкой.",
}


def _error_payload(code: str, message: str, details: Any = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details}}


async def _domain_error_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, DomainError):
        raise exc
    return JSONResponse(
        status_code=exc.http_status,
        content=_error_payload(exc.code, exc.message, exc.details),
    )


async def _validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, RequestValidationError):
        raise exc
    details = [
        {"field": ".".join(str(part) for part in error["loc"]), "message": error["msg"]}
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content=_error_payload("validation_failed", "Некорректные данные запроса", details),
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach domain and validation error handlers to the application."""
    app.add_exception_handler(DomainError, _domain_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_error_handler)
