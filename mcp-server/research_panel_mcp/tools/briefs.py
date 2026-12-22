"""Content brief tools: generation, listing and copywriter-ready markdown."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import Field, ValidationError
from research_panel.models.enums import Actor
from research_panel.schemas.analysis import PageType
from research_panel.schemas.brief import BriefPayload, ContentBriefCreate, ContentBriefRead

from research_panel_mcp.runtime import ToolRuntime
from research_panel_mcp.tools.common import domain_errors, validation_error
from research_panel_mcp.tools.waiting import wait_for_brief

BRIEF_POLL_SECONDS = 2.0


def register(mcp: FastMCP, runtime: ToolRuntime) -> None:
    """Attach content brief tools to the MCP server."""

    @mcp.tool()
    async def generate_content_brief(
        run_id: int,
        cluster_id: Annotated[
            str | None,
            Field(
                max_length=64,
                description="Кластер из анализа прогона. Без него берётся первый кластер.",
            ),
        ] = None,
        keyword: Annotated[
            str | None,
            Field(
                max_length=300,
                description="Целевой ключ. Если входит в кластер, кластер подставится сам.",
            ),
        ] = None,
        page_type: Annotated[
            PageType | None,
            Field(
                description="Тип страницы: landing, service, category, article или faq. "
                "Без значения берётся тип кластера.",
            ),
        ] = None,
        model: Annotated[
            str | None,
            Field(max_length=120, description="Модель LLM. Без значения берётся модель настроек."),
        ] = None,
        target_url: Annotated[
            str | None,
            Field(
                max_length=2000,
                description="Адрес существующей страницы проекта для контекста и ключей URL; "
                "без значения блок ключей URL не добавляется.",
            ),
        ] = None,
        wait: Annotated[
            bool,
            Field(description="Ждать готовности брифа вместо возврата pending."),
        ] = False,
        timeout_seconds: Annotated[
            int,
            Field(ge=1, le=900, description="Сколько секунд ждать при wait=true (до 900)."),
        ] = 120,
    ) -> dict[str, Any]:
        """Поставить в очередь контент-бриф по кластеру анализа прогона.

        Бриф собирает LLM из анализа запуска: структура страницы, объём, FAQ,
        разбор конкурентов, внутренние ссылки и чек-лист. Без cluster_id берётся
        первый кластер; keyword задаёт отдельный ключ, page_type переопределяет
        тип страницы. target_url добавляет в промпт сохранённые ключи URL и не
        меняет структуру записи брифа. С wait=true инструмент ждёт финального
        статуса и отдаёт готовый бриф, иначе возвращает pending с id для
        get_content_brief.
        Вызывай после wait_run, когда нужен бриф для копирайтера.
        """
        try:
            request = ContentBriefCreate(
                cluster_id=cluster_id,
                keyword=keyword,
                page_type=page_type,
                model=model,
                target_url=target_url,
            )
        except ValidationError as error:
            raise validation_error(str(error)) from error
        with domain_errors():
            async with runtime.services() as services:
                created = await services.briefs.start(run_id, request, actor=Actor.MCP)
            brief: ContentBriefRead = created
            timed_out = False
            if wait:
                brief, timed_out = await wait_for_brief(
                    runtime,
                    brief.id,
                    timeout_seconds=timeout_seconds,
                    poll_seconds=BRIEF_POLL_SECONDS,
                )
        payload: dict[str, Any] = brief.model_dump(mode="json")
        payload["timed_out"] = timed_out
        return payload

    @mcp.tool()
    async def list_content_briefs(
        run_id: int,
        limit: Annotated[
            int,
            Field(ge=1, le=200, description="Сколько брифов вернуть, начиная с новых."),
        ] = 20,
    ) -> list[dict[str, Any]]:
        """Показать краткую сводку контент-брифов прогона.

        Возвращает id, статус, целевой ключ, тип страницы, модель и ошибку без
        тяжёлого payload — по id затем вызывай get_content_brief. Брифы идут от
        новых к старым; limit ограничивает список.
        """
        with domain_errors():
            async with runtime.services() as services:
                briefs = await services.briefs.list_by_run(run_id)
        summaries: list[dict[str, Any]] = [
            brief.model_dump(mode="json", exclude={"payload"}) for brief in briefs[:limit]
        ]
        return summaries

    @mcp.tool()
    async def get_content_brief(
        brief_id: int,
        format: Annotated[
            Literal["json", "markdown"],
            Field(description="json — полный бриф со всеми полями; markdown — текст для копирайтера."),
        ] = "json",
    ) -> dict[str, Any] | str:
        """Вернуть контент-бриф по id.

        format=json отдаёт бриф целиком со статусом, ошибкой и payload; для
        pending или error payload будет null. format=markdown собирает готовый
        текст для копирайтера: мета-теги, структуру, ключи, FAQ, конкурентов,
        ссылки и чек-лист. Вызывай после generate_content_brief.
        """
        with domain_errors():
            async with runtime.services() as services:
                brief = await services.briefs.get(brief_id)
        if format == "markdown":
            return _render_markdown(brief)
        payload: dict[str, Any] = brief.model_dump(mode="json")
        return payload


def _render_markdown(brief: ContentBriefRead) -> str:
    lines: list[str] = [
        "# Контент-бриф",
        "",
        f"- **Статус:** {brief.status}",
        f"- **Целевой ключ:** {brief.target_keyword}",
        f"- **Тип страницы:** {brief.page_type}",
        f"- **Кластер:** {brief.cluster_id or '—'}",
        f"- **Модель:** {brief.model}",
        f"- **Создан:** {brief.created_at.isoformat()}",
    ]
    if brief.error is not None:
        code = f" ({brief.error_code})" if brief.error_code else ""
        lines.append(f"- **Ошибка:** {brief.error}{code}")
    payload = brief.payload
    if payload is None:
        lines.extend(["", "_Бриф ещё не готов._"])
        return "\n".join(lines)
    lines.extend(_payload_markdown(payload))
    return "\n".join(lines)


def _payload_markdown(payload: BriefPayload) -> list[str]:
    lines: list[str] = [
        "",
        f"## {payload.h1}",
        "",
        f"- **Meta title:** {payload.meta_title}",
        f"- **Meta description:** {payload.meta_description}",
        f"- **URL:** `{payload.url_slug}`",
        f"- **Интент:** {payload.search_intent} — {payload.search_intent_reason}",
        f"- **Объём:** {payload.total_word_count} слов — {payload.total_word_count_reason}",
    ]
    lines.extend(_list_block("Второстепенные ключи", payload.secondary_keywords))
    lines.extend(_list_block("Длинный хвост", payload.long_tail_keywords))
    if payload.outline:
        lines.extend(["", "## Структура", ""])
        for section in payload.outline:
            lines.append(f"### {section.h2}")
            lines.extend(f"- {item}" for item in section.h3)
            lines.extend(f"- {item}" for item in section.key_points)
            if section.keywords_to_use:
                lines.append(f"- Ключи: {', '.join(section.keywords_to_use)}")
            lines.append(f"- Объём: {section.word_count} слов")
            lines.append("")
    lines.extend(_list_block("Сущности и темы", payload.entities_and_topics))
    if payload.faq:
        lines.extend(["", "## FAQ", ""])
        for item in payload.faq:
            lines.extend([f"**{item.question}**", "", item.answer_hint, ""])
    if payload.competitor_analysis:
        lines.extend(["", "## Конкуренты", ""])
        for competitor in payload.competitor_analysis:
            position = f" (позиция {competitor.position})" if competitor.position is not None else ""
            lines.append(f"### {competitor.domain}{position}")
            if competitor.covers:
                lines.append(f"- Покрывает: {competitor.covers}")
            if competitor.weaknesses:
                lines.append(f"- Слабые места: {competitor.weaknesses}")
            if competitor.improvement:
                lines.append(f"- Сделать лучше: {competitor.improvement}")
            lines.append("")
    lines.extend(_list_block("Чем отстроиться", payload.differentiation))
    if payload.internal_links:
        lines.extend(["", "## Внутренние ссылки", ""])
        lines.extend(f"- `{link.anchor}` → {link.target_hint}" for link in payload.internal_links)
        lines.append("")
    lines.extend(_list_block("Медиа и элементы", payload.media_and_elements))
    lines.extend(_list_block("E-E-A-T", payload.eeat_signals))
    lines.extend(_list_block("Разметка Schema.org", payload.schema_markup))
    lines.extend(_list_block("Чек-лист перед публикацией", payload.checklist))
    return lines


def _list_block(title: str, values: list[str]) -> list[str]:
    if not values:
        return []
    return ["", f"## {title}", "", *(f"- {value}" for value in values)]
