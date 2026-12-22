"""Automatic competitor discovery tools."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from pydantic import Field
from research_panel.core.exceptions import DomainError
from research_panel.models.enums import Actor, DiscoveryMode
from research_panel.schemas.competitor_discovery import CompetitorDiscoveryStart

from research_panel_mcp.runtime import ToolRuntime
from research_panel_mcp.tools.common import domain_errors, tool_error
from research_panel_mcp.tools.waiting import wait_for_discovery

DISCOVERY_IN_PROGRESS = "discovery_in_progress"
DISCOVERY_POLL_SECONDS = 2.0


def register(mcp: FastMCP, runtime: ToolRuntime) -> None:
    """Attach competitor discovery tools to the MCP server."""

    @mcp.tool()
    async def discover_competitors(
        project_id: int,
        wait: Annotated[
            bool,
            Field(description="Ждать завершения поиска вместо возврата статуса pending."),
        ] = False,
        timeout_seconds: Annotated[
            int,
            Field(ge=1, le=900, description="Сколько секунд ждать при wait=true (до 900)."),
        ] = 120,
        mode: Annotated[
            DiscoveryMode,
            Field(
                description="Режим поиска: combined — все включённые источники и запросный сигнал "
                "SemRush; semrush — только SemRush по запросу."
            ),
        ] = DiscoveryMode.COMBINED,
        query: Annotated[
            str | None,
            Field(
                max_length=300,
                description="Высокочастотный запрос для сигнала SemRush; без значения берётся "
                "главный запрос проекта.",
            ),
        ] = None,
        include_keywords: Annotated[
            bool,
            Field(
                description="Собирать ключи добавленных конкурентов и добавлять их в запросы проекта "
                "до лимита 200."
            ),
        ] = True,
    ) -> dict[str, Any]:
        """Запустить автоматический поиск конкурентов и сбор их ключей.

        Режим combined собирает домены по выдаче, Keys.so и SemRush, режим
        semrush работает только по SemRush: `phrase_organic` по запросу и
        пересечение доменов, если задан site_url. Бэкенд оценивает кандидатов
        и добавляет сильных в реестр (не более 30 валидных), остальных оставляет
        предложениями; при include_keywords=true ключи конкурентов добавляются
        в запросы проекта до лимита 200. Если поиск уже идёт, инструмент
        подключается к нему по discovery_id из ошибки discovery_in_progress.
        При wait=true ждёт success, partial или error и возвращает запуск со
        stats (включая stats.keywords) и кандидатами. Вызывай, когда реестр
        конкурентов пуст или устарел; после — прими кандидатов через
        accept_competitor_candidates. Источник авторитета semrush_backlinks
        виден в source_statuses.
        """
        with domain_errors():
            options = CompetitorDiscoveryStart(
                mode=mode,
                query=query,
                include_keywords=include_keywords,
            )
            discovery_id = await _start_or_find_running(runtime, project_id, options)
            timed_out = False
            if wait:
                detail, timed_out = await wait_for_discovery(
                    runtime,
                    project_id,
                    discovery_id,
                    timeout_seconds=timeout_seconds,
                    poll_seconds=DISCOVERY_POLL_SECONDS,
                )
            else:
                async with runtime.services() as services:
                    detail = await services.discoveries.get(project_id, discovery_id)
        payload: dict[str, Any] = detail.model_dump(mode="json")
        payload["timed_out"] = timed_out
        return payload

    @mcp.tool()
    async def get_competitor_discovery(
        project_id: int,
        discovery_id: int | None = None,
    ) -> dict[str, Any]:
        """Вернуть запуск автопоиска конкурентов с кандидатами.

        Без discovery_id отдаёт последний запуск проекта; с id — конкретный.
        Кандидаты идут от лучшего score к худшему с источниками и причиной.
        В ответе есть mode, stats (auto_added, suggestions, keywords с
        добавленными ключами, дублями, пропуском по лимиту и остатком 200),
        source_statuses (serpapi, keysso, semrush, semrush_query, semrush_backlinks, keywords)
        и ошибка запуска. Вызывай после discover_competitors.
        """
        with domain_errors():
            async with runtime.services() as services:
                if discovery_id is None:
                    detail = await services.discoveries.latest(project_id)
                else:
                    detail = await services.discoveries.get(project_id, discovery_id)
        payload: dict[str, Any] = detail.model_dump(mode="json")
        return payload

    @mcp.tool()
    async def recalibrate_competitor_discovery(project_id: int) -> dict[str, Any]:
        """Пересчитать pending-кандидатов последнего автопоиска.

        Использует накопленную историю принятых и отклонённых кандидатов,
        обновляет score, порог и веса, не вызывая провайдеров и не добавляя
        конкурентов автоматически. Пишет audit_log. Вызывай после серии
        accept/reject, чтобы уточнить выдачу без нового поиска.
        """
        with domain_errors():
            async with runtime.services() as services:
                detail = await services.discoveries.recalibrate(project_id, actor=Actor.MCP)
        payload: dict[str, Any] = detail.model_dump(mode="json")
        return payload

    @mcp.tool()
    async def accept_competitor_candidates(
        project_id: int,
        candidate_ids: Annotated[
            list[int],
            Field(min_length=1, description="Идентификаторы кандидатов из запуска автопоиска."),
        ],
    ) -> dict[str, Any]:
        """Принять кандидатов автопоиска и добавить их в реестр конкурентов.

        Уже существующие домены возвращаются в duplicates, превышение лимита
        30 валидных конкурентов даёт limit_exceeded. Изменение пишется в
        audit_log. Вызывай после get_competitor_discovery, чтобы закрепить
        выбранных кандидатов.
        """
        with domain_errors():
            async with runtime.services() as services:
                result = await services.discoveries.accept(
                    project_id,
                    candidate_ids,
                    actor=Actor.MCP,
                )
        payload: dict[str, Any] = result.model_dump(mode="json")
        return payload

    @mcp.tool()
    async def reject_competitor_candidates(
        project_id: int,
        candidate_ids: Annotated[
            list[int],
            Field(min_length=1, description="Идентификаторы кандидатов из запуска автопоиска."),
        ],
    ) -> dict[str, Any]:
        """Отклонить кандидатов автопоиска, чтобы их не предлагали повторно.

        Возвращает число отклонённых. Изменение пишется в audit_log. Вызывай
        после get_competitor_discovery, когда кандидат не подходит проекту.
        """
        with domain_errors():
            async with runtime.services() as services:
                result = await services.discoveries.reject(
                    project_id,
                    candidate_ids,
                    actor=Actor.MCP,
                )
        payload: dict[str, Any] = result.model_dump(mode="json")
        return payload


async def _start_or_find_running(
    runtime: ToolRuntime,
    project_id: int,
    payload: CompetitorDiscoveryStart,
) -> int:
    async with runtime.services() as services:
        try:
            started = await services.discoveries.start(
                project_id,
                actor=Actor.MCP,
                payload=payload,
            )
        except DomainError as error:
            if error.code != DISCOVERY_IN_PROGRESS:
                raise
            return _discovery_id_from(error)
        return started.id


def _discovery_id_from(error: DomainError) -> int:
    details = error.details
    if isinstance(details, Mapping):
        discovery_id = details.get("discovery_id")
        if isinstance(discovery_id, int):
            return discovery_id
    raise tool_error(error)
