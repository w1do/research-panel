"""Region catalogue endpoint."""

from __future__ import annotations

from fastapi import APIRouter

from research_panel.api.errors import UNAUTHORIZED_RESPONSE
from research_panel.schemas.meta import RegionRead
from research_panel.services.regions import list_regions as regions_catalog

router = APIRouter(prefix="/meta", tags=["meta"])


@router.get(
    "/regions",
    response_model=list[RegionRead],
    summary="Справочник регионов",
    response_description="Регионы с кодами баз Keys.so и Semrush и параметрами Google и Яндекса.",
    responses={401: UNAUTHORIZED_RESPONSE},
)
async def list_regions() -> list[RegionRead]:
    """Возвращает регионы, доступные для съёма выдачи.

    Для каждого региона отдаются коды баз Keys.so и Semrush и готовые параметры Google и Яндекса,
    чтобы интерфейс не собирал их вручную. Требует авторизации администратора; данные статичны
    и не меняются между запросами.
    """
    return [RegionRead.model_validate(region) for region in regions_catalog()]
