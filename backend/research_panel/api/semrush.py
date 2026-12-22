from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Body, Path, Query

from research_panel.api.deps import SessionDep, SettingsDep
from research_panel.api.errors import (
    NOT_FOUND_RESPONSE,
    UNAUTHORIZED_RESPONSE,
    UPSTREAM_RESPONSE,
    VALIDATION_RESPONSE,
)
from research_panel.schemas.semrush import (
    ChangesKind,
    DomainBacklinksRead,
    DomainOverviewRead,
    DomainPagesRead,
    GapKind,
    KeywordGapRead,
    KeywordMetricsRead,
    KeywordMetricsRequest,
    PositionChangesRead,
    PositionChangeType,
    SerpFeaturesRead,
    UrlKeywordsRead,
)
from research_panel.services.factory import build_services

router = APIRouter(prefix="/projects", tags=["semrush"])

ProjectId = Annotated[
    int,
    Path(description="Идентификатор проекта.", examples=[1]),
]
DomainPath = Annotated[
    str,
    Path(
        description="Домен или URL; нормализуется до домена без схемы и www.",
        examples=["competitor.ru"],
    ),
]
MonthQuery = Annotated[
    str | None,
    Query(
        pattern=r"^\d{4}-(0[1-9]|1[0-2])$",
        description="Месяц в формате YYYY-MM; null — текущий месяц UTC.",
        examples=["2026-12"],
    ),
]
RefreshQuery = Annotated[
    bool,
    Query(description="true — обойти сохранённые данные и запросить SemRush заново."),
]


@router.post(
    "/{project_id}/semrush/keyword-metrics",
    response_model=KeywordMetricsRead,
    summary="Массовые метрики ключей",
    response_description="Метрики ключей из SemRush v4 и оценка расхода.",
    description=(
        "Возвращает метрики ключей проекта из SemRush v4. Без тела и без `keywords`/`query_ids` "
        "берутся все запросы проекта, но не более 200. Ключи нормализуются, дедуплицируются и "
        "режутся на батчи до 100; каждый батч — один запрос к `/keywords/v1/metrics` (20 units за "
        "запрос). Свежие строки таблицы `keyword_metrics` отдаются без обращения к провайдеру; "
        "`refresh=true` обновляет их. `dry_run=true` не вызывает SemRush и возвращает число "
        "запросов и оценку units. При выключенном или не настроенном модуле вернётся `422` с "
        "кодом `module_not_available`, при ошибке провайдера — `502` с кодом `provider_error`. "
        "Требует авторизации администратора."
    ),
    responses={
        401: UNAUTHORIZED_RESPONSE,
        404: NOT_FOUND_RESPONSE,
        422: VALIDATION_RESPONSE,
        502: UPSTREAM_RESPONSE,
    },
)
async def keyword_metrics(
    project_id: ProjectId,
    session: SessionDep,
    settings: SettingsDep,
    payload: Annotated[KeywordMetricsRequest | None, Body()] = None,
) -> KeywordMetricsRead:
    request = payload or KeywordMetricsRequest()
    return await build_services(session, settings).semrush.get_keyword_metrics(
        project_id,
        query_ids=request.query_ids,
        keywords=request.keywords,
        month=request.month,
        refresh=request.refresh,
        dry_run=request.dry_run,
    )


@router.get(
    "/{project_id}/semrush/domains/{domain}/overview",
    response_model=DomainOverviewRead,
    summary="Обзор домена и история",
    response_description="Последняя сводка домена и месячная история.",
    description=(
        "Возвращает обзор домена и месячную историю из SemRush v4. Текущий месяц берётся из "
        "`/domain-summaries/monthly`, отсутствующие прошлые месяцы — из "
        "`/domain-summaries/trend/monthly`; успешные строки сохраняются в "
        "`domain_metrics_monthly`. Свежие сохранённые строки отдаются без обращения к провайдеру, "
        "`refresh=true` обновляет их. Частичный сбой одного из отчётов даёт `warnings` и "
        "доступные данные; полный отказ — `502` с кодом `provider_error`. Выключенный модуль — "
        "`422` с кодом `module_not_available`. Требует авторизации администратора."
    ),
    responses={
        401: UNAUTHORIZED_RESPONSE,
        404: NOT_FOUND_RESPONSE,
        422: VALIDATION_RESPONSE,
        502: UPSTREAM_RESPONSE,
    },
)
async def domain_overview(
    project_id: ProjectId,
    domain: DomainPath,
    session: SessionDep,
    settings: SettingsDep,
    months: Annotated[
        int,
        Query(ge=1, le=24, description="Глубина истории в месяцах, от 1 до 24."),
    ] = 12,
    refresh: RefreshQuery = False,
) -> DomainOverviewRead:
    return await build_services(session, settings).semrush.get_domain_overview(
        project_id,
        domain=domain,
        months=months,
        refresh=refresh,
    )


@router.get(
    "/{project_id}/semrush/domains/{domain}/backlinks",
    response_model=DomainBacklinksRead,
    summary="Обратные ссылки домена",
    response_description="Обзор обратных ссылок домена с временем получения.",
    description=(
        "Возвращает обзор обратных ссылок домена из SemRush v4. Запрос к `/backlinks/v1/overview` "
        "тарифицируется 45 units и выполняется только при отсутствии свежей строки "
        "`domain_backlinks` или при `refresh=true`. При выключенном модуле вернётся `422` с кодом "
        "`module_not_available`, при ошибке провайдера — `502` с кодом `provider_error`. Требует "
        "авторизации администратора."
    ),
    responses={
        401: UNAUTHORIZED_RESPONSE,
        404: NOT_FOUND_RESPONSE,
        422: VALIDATION_RESPONSE,
        502: UPSTREAM_RESPONSE,
    },
)
async def domain_backlinks(
    project_id: ProjectId,
    domain: DomainPath,
    session: SessionDep,
    settings: SettingsDep,
    refresh: RefreshQuery = False,
) -> DomainBacklinksRead:
    return await build_services(session, settings).semrush.get_domain_backlinks(
        project_id,
        domain=domain,
        refresh=refresh,
    )


@router.get(
    "/{project_id}/semrush/serp",
    response_model=SerpFeaturesRead,
    summary="SERP-фичи ключа",
    response_description="Органическая выдача ключа, SERP-фичи, PAA и AI Overview.",
    description=(
        "Возвращает органическую выдачу и SERP-фичи ключа из SemRush v4. Запрос к "
        "`/keywords/organic-search/serp-results/monthly` тарифицируется за строку; `limit` "
        "ограничен сотней для контроля расхода. Результат сохраняется в `semrush_insights` (kind "
        "`serp_results`) и отдаётся из сохранённого без units, пока свеж и покрывает запрошенный "
        "`limit` и месяц; `refresh=true` обновляет данные. При выключенном модуле вернётся `422` "
        "с кодом `module_not_available`, при ошибке провайдера — `502` с кодом `provider_error`. "
        "Требует авторизации администратора."
    ),
    responses={
        401: UNAUTHORIZED_RESPONSE,
        404: NOT_FOUND_RESPONSE,
        422: VALIDATION_RESPONSE,
        502: UPSTREAM_RESPONSE,
    },
)
async def serp_features(
    project_id: ProjectId,
    session: SessionDep,
    settings: SettingsDep,
    keyword: Annotated[
        str | None,
        Query(
            max_length=300,
            description="Ключевая фраза; null — главный запрос проекта.",
            examples=["пластиковые окна"],
        ),
    ] = None,
    limit: Annotated[
        int,
        Query(ge=1, le=100, description="Сколько строк выдачи запросить, от 1 до 100."),
    ] = 10,
    month: MonthQuery = None,
    refresh: RefreshQuery = False,
) -> SerpFeaturesRead:
    return await build_services(session, settings).semrush.get_serp_features(
        project_id,
        keyword=keyword,
        limit=limit,
        month=month,
        refresh=refresh,
    )


@router.get(
    "/{project_id}/semrush/gap",
    response_model=KeywordGapRead,
    summary="Keyword Gap с конкурентом",
    response_description="Строки разрывов ключей между своим сайтом и конкурентом.",
    description=(
        "Возвращает Keyword Gap из SemRush v4. Свой домен берётся из `site_url` проекта, домен "
        "конкурента обязателен. По умолчанию запрашивается только тип `missing`; допустимы "
        "`missing`, `weak`, `strong`, `common`. Результат сохраняется в `semrush_insights` (kind "
        "`gap`) и отдаётся из сохранённого без units, пока свеж и совпадает с запрошенными "
        "параметрами; `refresh=true` обновляет данные. `dry_run=true` не вызывает провайдера и "
        "возвращает оценку расхода `limit × 20` units. При выключенном модуле вернётся `422` с "
        "кодом `module_not_available`, при ошибке провайдера — `502` с кодом `provider_error`. "
        "Требует авторизации администратора."
    ),
    responses={
        401: UNAUTHORIZED_RESPONSE,
        404: NOT_FOUND_RESPONSE,
        422: VALIDATION_RESPONSE,
        502: UPSTREAM_RESPONSE,
    },
)
async def keyword_gap(
    project_id: ProjectId,
    session: SessionDep,
    settings: SettingsDep,
    competitor: Annotated[
        str,
        Query(
            min_length=1,
            max_length=255,
            description="Домен конкурента без схемы; нормализуется.",
            examples=["competitor.ru"],
        ),
    ],
    gap_type: Annotated[
        GapKind,
        Query(description="Тип разрыва: missing, weak, strong или common."),
    ] = "missing",
    limit: Annotated[
        int,
        Query(ge=1, le=500, description="Сколько строк запросить, от 1 до 500."),
    ] = 50,
    offset: Annotated[
        int,
        Query(ge=0, description="Смещение по строкам для пагинации."),
    ] = 0,
    month: MonthQuery = None,
    refresh: RefreshQuery = False,
    dry_run: Annotated[
        bool,
        Query(description="true — оценить расход без обращения к SemRush."),
    ] = False,
) -> KeywordGapRead:
    return await build_services(session, settings).semrush.get_keyword_gap(
        project_id,
        competitor=competitor,
        gap_type=gap_type,
        limit=limit,
        offset=offset,
        month=month,
        refresh=refresh,
        dry_run=dry_run,
    )


@router.get(
    "/{project_id}/semrush/domains/{domain}/pages",
    response_model=DomainPagesRead,
    summary="Страницы домена",
    response_description="Страницы домена с органическими позициями, трафиком и интентами.",
    description=(
        "Возвращает страницы домена из SemRush v4. Без `domain` берётся домен из `site_url` "
        "проекта. Результат сохраняется в `semrush_insights` (kind `pages`) и используется для "
        "сопоставления кластеров существующим страницам и подсказок перелинковки в брифе. "
        "Свежие сохранённые строки отдаются без units; `refresh=true` обновляет данные. При "
        "выключенном модуле вернётся `422` с кодом `module_not_available`, при ошибке "
        "провайдера — `502` с кодом `provider_error`. Требует авторизации администратора."
    ),
    responses={
        401: UNAUTHORIZED_RESPONSE,
        404: NOT_FOUND_RESPONSE,
        422: VALIDATION_RESPONSE,
        502: UPSTREAM_RESPONSE,
    },
)
async def domain_pages(
    project_id: ProjectId,
    domain: DomainPath,
    session: SessionDep,
    settings: SettingsDep,
    limit: Annotated[
        int,
        Query(ge=1, le=500, description="Сколько страниц запросить, от 1 до 500."),
    ] = 100,
    offset: Annotated[
        int,
        Query(ge=0, description="Смещение по строкам для пагинации."),
    ] = 0,
    month: MonthQuery = None,
    refresh: RefreshQuery = False,
) -> DomainPagesRead:
    return await build_services(session, settings).semrush.get_domain_pages(
        project_id,
        domain=domain,
        limit=limit,
        offset=offset,
        month=month,
        refresh=refresh,
    )


@router.get(
    "/{project_id}/semrush/url-keywords",
    response_model=UrlKeywordsRead,
    summary="Ключи URL",
    response_description="Ключи страницы с позициями, частотностью, Kd, интентами и трафиком.",
    description=(
        "Возвращает ключи конкретного URL из SemRush v4 (scope PAGE). URL обязателен и "
        "нормализуется; невалидный адрес даёт `422 validation_failed`. Результат сохраняется в "
        "`semrush_insights` (kind `url_keywords`) и используется в брифе при переданном "
        "`target_url` и для признака каннибализации кластера. Свежие сохранённые строки отдаются "
        "без units; `refresh=true` обновляет данные. При выключенном модуле вернётся `422` с "
        "кодом `module_not_available`, при ошибке провайдера — `502` с кодом `provider_error`. "
        "Требует авторизации администратора."
    ),
    responses={
        401: UNAUTHORIZED_RESPONSE,
        404: NOT_FOUND_RESPONSE,
        422: VALIDATION_RESPONSE,
        502: UPSTREAM_RESPONSE,
    },
)
async def url_keywords(
    project_id: ProjectId,
    session: SessionDep,
    settings: SettingsDep,
    url: Annotated[
        str,
        Query(
            min_length=1,
            max_length=2000,
            description="Абсолютный URL http(s); нормализуется.",
            examples=["https://own.ru/uslugi/okna"],
        ),
    ],
    limit: Annotated[
        int,
        Query(ge=1, le=500, description="Сколько строк запросить, от 1 до 500."),
    ] = 100,
    offset: Annotated[
        int,
        Query(ge=0, description="Смещение по строкам для пагинации."),
    ] = 0,
    month: MonthQuery = None,
    refresh: RefreshQuery = False,
) -> UrlKeywordsRead:
    return await build_services(session, settings).semrush.get_url_keywords(
        project_id,
        url=url,
        limit=limit,
        offset=offset,
        month=month,
        refresh=refresh,
    )


@router.get(
    "/{project_id}/semrush/changes",
    response_model=PositionChangesRead,
    summary="Изменения позиций",
    response_description="Новые, потерянные, выросшие и упавшие позиции со сводкой по типам.",
    description=(
        "Возвращает изменения позиций ключей или страниц домена из SemRush v4. `kind` — "
        "`keywords` или `pages`, `change` — `new`, `lost`, `rise` или `fall` (без значения — все "
        "типы). Домен по умолчанию берётся из `site_url` проекта. Результат сохраняется в "
        "`semrush_insights` (kind `changes_keywords` или `changes_pages`) и используется для "
        "быстрых побед 8–20 в анализе. Свежие сохранённые строки отдаются без units; "
        "`refresh=true` обновляет данные. При выключенном модуле вернётся `422` с кодом "
        "`module_not_available`, при ошибке провайдера — `502` с кодом `provider_error`. Требует "
        "авторизации администратора."
    ),
    responses={
        401: UNAUTHORIZED_RESPONSE,
        404: NOT_FOUND_RESPONSE,
        422: VALIDATION_RESPONSE,
        502: UPSTREAM_RESPONSE,
    },
)
async def position_changes(
    project_id: ProjectId,
    session: SessionDep,
    settings: SettingsDep,
    kind: Annotated[
        ChangesKind,
        Query(description="Что сравнивать: keywords или pages."),
    ] = "keywords",
    change: Annotated[
        PositionChangeType | None,
        Query(description="Фильтр по типу изменения: new, lost, rise или fall."),
    ] = None,
    domain: Annotated[
        str | None,
        Query(
            max_length=255,
            description="Домен или URL; null — домен из site_url проекта.",
            examples=["own.ru"],
        ),
    ] = None,
    limit: Annotated[
        int,
        Query(ge=1, le=500, description="Сколько строк запросить, от 1 до 500."),
    ] = 100,
    offset: Annotated[
        int,
        Query(ge=0, description="Смещение по строкам для пагинации."),
    ] = 0,
    month: MonthQuery = None,
    refresh: RefreshQuery = False,
) -> PositionChangesRead:
    return await build_services(session, settings).semrush.get_position_changes(
        project_id,
        kind=kind,
        change=change,
        domain=domain,
        limit=limit,
        offset=offset,
        month=month,
        refresh=refresh,
    )
