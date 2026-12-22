"""SemRush v4 insights tools."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import Field
from research_panel.schemas.semrush import GapKind, PositionChangeType

from research_panel_mcp.runtime import ToolRuntime
from research_panel_mcp.tools.common import domain_errors, validation_error

MONTH_PATTERN = r"^\d{4}-(0[1-9]|1[0-2])$"


def register(mcp: FastMCP, runtime: ToolRuntime) -> None:
    """Attach SemRush insight tools to the MCP server."""

    @mcp.tool()
    async def get_keyword_metrics(
        project_id: int,
        query_ids: Annotated[
            list[int] | None,
            Field(
                max_length=200,
                description="Идентификаторы запросов проекта; null — все запросы или keywords.",
            ),
        ] = None,
        keywords: Annotated[
            list[str] | None,
            Field(
                max_length=200,
                description="Явный список ключей; null — только запросы проекта.",
            ),
        ] = None,
        month: Annotated[
            str | None,
            Field(pattern=MONTH_PATTERN, description="Месяц YYYY-MM; null — текущий месяц UTC."),
        ] = None,
        refresh: Annotated[
            bool,
            Field(description="true — обойти сохранённые данные и запросить SemRush заново."),
        ] = False,
        dry_run: Annotated[
            bool,
            Field(description="true — оценить число запросов и units без обращения к SemRush."),
        ] = False,
    ) -> dict[str, Any]:
        """Массовые метрики ключей из SemRush v4.

        Возвращает метрики ключей проекта: частотность, CPC, Kd, конкуренцию,
        интенты, тренды и SERP-фичи. Без keywords и query_ids берутся все
        запросы проекта до 200, батчи по 100 ключей (20 units за батч). Свежие
        сохранённые строки отдаются без расхода; refresh=true обновляет данные.
        dry_run=true не вызывает провайдера и возвращает requests и
        estimated_units. При выключенном модуле — module_not_available, при
        ошибке провайдера — provider_error.
        """
        with domain_errors():
            async with runtime.services() as services:
                result = await services.semrush.get_keyword_metrics(
                    project_id,
                    query_ids=query_ids,
                    keywords=keywords,
                    month=month,
                    refresh=refresh,
                    dry_run=dry_run,
                )
        return result.model_dump(mode="json")

    @mcp.tool()
    async def get_domain_overview(
        project_id: int,
        domain: Annotated[
            str | None,
            Field(
                max_length=255,
                description="Домен или URL; null — домен из site_url проекта.",
            ),
        ] = None,
        months: Annotated[
            int,
            Field(ge=1, le=24, description="Глубина истории в месяцах, от 1 до 24."),
        ] = 12,
        refresh: Annotated[
            bool,
            Field(description="true — обойти сохранённые данные и запросить SemRush заново."),
        ] = False,
    ) -> dict[str, Any]:
        """Обзор домена и месячная история из SemRush v4.

        Отдаёт latest (rank, органические позиции и трафик, позиции 1–3, 4–10,
        11–20, новые и потерянные ключи, брендовый трафик) и history по месяцам.
        Домен по умолчанию берётся из site_url проекта. Свежие строки отдаются
        без units; refresh=true обновляет. Частичный сбой истории даёт warnings,
        полный отказ — provider_error, выключенный модуль — module_not_available.
        """
        with domain_errors():
            async with runtime.services() as services:
                result = await services.semrush.get_domain_overview(
                    project_id,
                    domain=domain,
                    months=months,
                    refresh=refresh,
                )
        return result.model_dump(mode="json")

    @mcp.tool()
    async def get_domain_backlinks(
        project_id: int,
        domain: Annotated[
            str | None,
            Field(
                max_length=255,
                description="Домен или URL; null — домен из site_url проекта.",
            ),
        ] = None,
        refresh: Annotated[
            bool,
            Field(description="true — обойти сохранённые данные и запросить SemRush заново."),
        ] = False,
    ) -> dict[str, Any]:
        """Обзор обратных ссылок домена из SemRush v4.

        Возвращает score, число ссылок и доменов, follows/nofollows, новые и
        потерянные ссылки, fetched_at и source. Запрос тарифицируется 45 units и
        выполняется только без свежей сохранённой строки или при refresh=true.
        Домен по умолчанию — site_url проекта. Выключенный модуль —
        module_not_available, ошибка провайдера — provider_error.
        """
        with domain_errors():
            async with runtime.services() as services:
                result = await services.semrush.get_domain_backlinks(
                    project_id,
                    domain=domain,
                    refresh=refresh,
                )
        return result.model_dump(mode="json")

    @mcp.tool()
    async def get_serp_features(
        project_id: int,
        keyword: Annotated[
            str | None,
            Field(
                max_length=300,
                description="Ключевая фраза; null — главный запрос проекта.",
            ),
        ] = None,
        limit: Annotated[
            int,
            Field(ge=1, le=100, description="Сколько строк выдачи запросить, от 1 до 100."),
        ] = 10,
        month: Annotated[
            str | None,
            Field(pattern=MONTH_PATTERN, description="Месяц YYYY-MM; null — текущий месяц UTC."),
        ] = None,
        refresh: Annotated[
            bool,
            Field(description="true — обойти сохранённые данные и запросить SemRush заново."),
        ] = False,
    ) -> dict[str, Any]:
        """Органическая выдача и SERP-фичи ключа из SemRush v4.

        Возвращает результаты выдачи (позиция, домен, URL, трафик, SERP-фичи),
        признаки paa_present и ai_overview_present, fetched_at. Ключ по умолчанию
        — главный запрос проекта. limit 1..100 ограничивает расход (10 units за
        строку). Свежие сохранённые данные отдаются без units; refresh=true
        обновляет. Выключенный модуль — module_not_available, ошибка провайдера
        — provider_error.
        """
        with domain_errors():
            async with runtime.services() as services:
                result = await services.semrush.get_serp_features(
                    project_id,
                    keyword=keyword,
                    limit=limit,
                    month=month,
                    refresh=refresh,
                )
        return result.model_dump(mode="json")

    @mcp.tool()
    async def get_keyword_gap(
        project_id: int,
        competitor: Annotated[
            str,
            Field(
                min_length=1,
                max_length=255,
                description="Домен конкурента без схемы.",
            ),
        ],
        gap_type: Annotated[
            GapKind,
            Field(description="Тип разрыва: missing, weak, strong или common."),
        ] = "missing",
        limit: Annotated[
            int,
            Field(ge=1, le=500, description="Сколько строк запросить, от 1 до 500."),
        ] = 50,
        offset: Annotated[
            int,
            Field(ge=0, description="Смещение по строкам для пагинации."),
        ] = 0,
        month: Annotated[
            str | None,
            Field(pattern=MONTH_PATTERN, description="Месяц YYYY-MM; null — текущий месяц UTC."),
        ] = None,
        refresh: Annotated[
            bool,
            Field(description="true — обойти сохранённые данные и запросить SemRush заново."),
        ] = False,
        dry_run: Annotated[
            bool,
            Field(description="true — оценить расход без обращения к SemRush."),
        ] = False,
    ) -> dict[str, Any]:
        """Keyword Gap: ключи, где конкурент обходит свой сайт.

        Свой домен берётся из site_url проекта, competitor обязателен. По
        умолчанию запрашивается только MISSING; допустимы missing, weak, strong
        и common. Строки содержат позиции и URL обеих сторон, частотность, Kd и
        интенты; результат сохраняется в semrush_insights (kind gap, subject —
        домен конкурента). dry_run=true возвращает estimated_units = limit × 20
        без запроса. При выключенном модуле — module_not_available, без site_url
        или неверных параметрах — validation_failed, ошибке провайдера —
        provider_error.
        """
        if not competitor.strip():
            raise validation_error("competitor обязателен")
        with domain_errors():
            async with runtime.services() as services:
                result = await services.semrush.get_keyword_gap(
                    project_id,
                    competitor=competitor,
                    gap_type=gap_type,
                    limit=limit,
                    offset=offset,
                    month=month,
                    refresh=refresh,
                    dry_run=dry_run,
                )
        return result.model_dump(mode="json")

    @mcp.tool()
    async def get_domain_pages(
        project_id: int,
        domain: Annotated[
            str | None,
            Field(
                max_length=255,
                description="Домен или URL; null — домен из site_url проекта.",
            ),
        ] = None,
        limit: Annotated[
            int,
            Field(ge=1, le=500, description="Сколько страниц запросить, от 1 до 500."),
        ] = 100,
        offset: Annotated[
            int,
            Field(ge=0, description="Смещение по строкам для пагинации."),
        ] = 0,
        month: Annotated[
            str | None,
            Field(pattern=MONTH_PATTERN, description="Месяц YYYY-MM; null — текущий месяц UTC."),
        ] = None,
        refresh: Annotated[
            bool,
            Field(description="true — обойти сохранённые данные и запросить SemRush заново."),
        ] = False,
    ) -> dict[str, Any]:
        """Страницы домена из SemRush v4 (organic-search/pages/monthly).

        Возвращает URL, число органических позиций, трафик, долю трафика и
        разбивку по интентам. Домен по умолчанию — site_url проекта; результат
        сохраняется в semrush_insights (kind pages) и сопоставляется кластерам
        анализа как существующие страницы. Свежие данные отдаются без units;
        refresh=true обновляет. Выключенный модуль — module_not_available, ошибка
        провайдера — provider_error.
        """
        with domain_errors():
            async with runtime.services() as services:
                result = await services.semrush.get_domain_pages(
                    project_id,
                    domain=domain,
                    limit=limit,
                    offset=offset,
                    month=month,
                    refresh=refresh,
                )
        return result.model_dump(mode="json")

    @mcp.tool()
    async def get_url_keywords(
        project_id: int,
        url: Annotated[
            str,
            Field(
                min_length=1,
                max_length=2000,
                description="Абсолютный URL http(s); нормализуется.",
            ),
        ],
        limit: Annotated[
            int,
            Field(ge=1, le=500, description="Сколько строк запросить, от 1 до 500."),
        ] = 100,
        offset: Annotated[
            int,
            Field(ge=0, description="Смещение по строкам для пагинации."),
        ] = 0,
        month: Annotated[
            str | None,
            Field(pattern=MONTH_PATTERN, description="Месяц YYYY-MM; null — текущий месяц UTC."),
        ] = None,
        refresh: Annotated[
            bool,
            Field(description="true — обойти сохранённые данные и запросить SemRush заново."),
        ] = False,
    ) -> dict[str, Any]:
        """Ключи конкретного URL из SemRush v4 (scope PAGE).

        Возвращает ключи с позицией, прошлой позицией, частотностью, Kd,
        интентами, трафиком и URL. URL обязателен и нормализуется; невалидный
        адрес — validation_failed. Результат сохраняется в semrush_insights
        (kind url_keywords, subject — нормализованный URL) и используется в брифе
        при target_url и для признака каннибализации. Свежие данные отдаются без
        units; refresh=true обновляет. Выключенный модуль —
        module_not_available, ошибка провайдера — provider_error.
        """
        if not url.strip():
            raise validation_error("url обязателен")
        with domain_errors():
            async with runtime.services() as services:
                result = await services.semrush.get_url_keywords(
                    project_id,
                    url=url,
                    limit=limit,
                    offset=offset,
                    month=month,
                    refresh=refresh,
                )
        return result.model_dump(mode="json")

    @mcp.tool()
    async def get_position_changes(
        project_id: int,
        kind: Annotated[
            Literal["keywords", "pages"],
            Field(description="Что сравнивать: keywords или pages."),
        ] = "keywords",
        change: Annotated[
            PositionChangeType | None,
            Field(description="Фильтр по типу изменения: new, lost, rise или fall."),
        ] = None,
        domain: Annotated[
            str | None,
            Field(
                max_length=255,
                description="Домен или URL; null — домен из site_url проекта.",
            ),
        ] = None,
        limit: Annotated[
            int,
            Field(ge=1, le=500, description="Сколько строк запросить, от 1 до 500."),
        ] = 100,
        offset: Annotated[
            int,
            Field(ge=0, description="Смещение по строкам для пагинации."),
        ] = 0,
        month: Annotated[
            str | None,
            Field(pattern=MONTH_PATTERN, description="Месяц YYYY-MM; null — текущий месяц UTC."),
        ] = None,
        refresh: Annotated[
            bool,
            Field(description="true — обойти сохранённые данные и запросить SemRush заново."),
        ] = False,
    ) -> dict[str, Any]:
        """Изменения позиций keywords или pages из SemRush v4.

        Возвращает items с keyword или url, позицией, прошлой позицией и типом
        new/lost/rise/fall, а также summary со счётчиками по всем типам. Фильтр
        change применяется к items. Домен по умолчанию — site_url проекта;
        результат сохраняется в semrush_insights (kind changes_keywords или
        changes_pages) и используется для быстрых побед 8–20 в анализе. Свежие
        данные отдаются без units; refresh=true обновляет. Выключенный модуль —
        module_not_available, ошибка провайдера — provider_error.
        """
        with domain_errors():
            async with runtime.services() as services:
                result = await services.semrush.get_position_changes(
                    project_id,
                    kind=kind,
                    change=change,
                    domain=domain,
                    limit=limit,
                    offset=offset,
                    month=month,
                    refresh=refresh,
                )
        return result.model_dump(mode="json")
