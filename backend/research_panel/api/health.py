"""Unauthenticated liveness probe."""

from __future__ import annotations

from fastapi import APIRouter

from research_panel import __version__
from research_panel.schemas.health import HealthRead

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthRead,
    summary="Проверка доступности сервиса",
    response_description="Сервис работает, версия отдана в поле version.",
)
async def health() -> HealthRead:
    """Возвращает версию работающего API.

    Не требует авторизации, не обращается к базе данных и не имеет побочных эффектов, поэтому
    подходит для liveness-проб и проверок балансировщика.
    """
    return HealthRead(version=__version__)
