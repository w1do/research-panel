"""Provider spend summary endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Query

from research_panel.api.deps import SessionDep
from research_panel.api.errors import UNAUTHORIZED_RESPONSE, VALIDATION_RESPONSE
from research_panel.schemas.spend import ProviderSpendRead, SpendRead
from research_panel.services.spend import SpendService, validate_period

router = APIRouter(prefix="/spend", tags=["spend"])


@router.get(
    "",
    response_model=SpendRead,
    summary="Расходы провайдеров за месяц",
    response_description="Запросы, кредиты и лимиты по провайдерам и проектам.",
    responses={401: UNAUTHORIZED_RESPONSE, 422: VALIDATION_RESPONSE},
)
async def get_spend(
    session: SessionDep,
    period: str | None = Query(
        default=None,
        description="Месяц в формате YYYY-MM; по умолчанию текущий месяц UTC.",
        examples=["2026-12"],
    ),
) -> SpendRead:
    """Возвращает расходы всех провайдеров за календарный месяц.

    Период считается по UTC. Ошибка формата даёт `validation_failed`. Требует
    авторизации администратора.
    """
    selected = validate_period(period)
    summary = await SpendService(session).summary(selected)
    return SpendRead(
        period=summary.period,
        warn_percent=summary.warn_percent,
        providers=[ProviderSpendRead.model_validate(item) for item in summary.providers],
    )
