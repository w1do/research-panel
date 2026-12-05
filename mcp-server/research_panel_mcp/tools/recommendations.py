"""Reading stored LLM recommendations of a run."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from research_panel_mcp.runtime import ToolRuntime
from research_panel_mcp.tools.common import domain_errors


def register(mcp: FastMCP, runtime: ToolRuntime) -> None:
    """Attach recommendation tools to the MCP server."""

    @mcp.tool()
    async def get_recommendation(
        run_id: int,
        format: Annotated[
            Literal["json", "markdown"],
            Field(description="json — полная рекомендация; markdown — текст для копирайтера и агента."),
        ] = "json",
    ) -> dict[str, Any] | str | None:
        """Вернуть последнюю LLM-рекомендацию прогона или null, если её ещё нет.

        Содержит title, description, h1, summary, content_plan,
        competitor_insights, keyword_strategy, cluster_plan, quick_wins,
        opportunity_plan и error_code. format=markdown собирает текст с планом
        страниц и свободным спросом для копирайтера. Если рекомендация ещё
        генерируется, повтори вызов позже или используй
        regenerate_recommendation.
        """
        with domain_errors():
            async with runtime.services() as services:
                detail = await services.runs.get_detail(run_id)
        recommendation = detail.recommendation
        if recommendation is None:
            return None
        dumped: dict[str, Any] = recommendation.model_dump(mode="json")
        if format == "markdown":
            return _render_markdown(dumped)
        return dumped


def _render_markdown(dumped: dict[str, Any]) -> str:
    lines: list[str] = ["# Рекомендация", ""]
    lines.append(f"- **Статус:** {dumped.get('status') or 'unknown'}")
    if dumped.get("model"):
        lines.append(f"- **Модель:** {dumped['model']}")
    if dumped.get("error"):
        code = f" ({dumped['error_code']})" if dumped.get("error_code") else ""
        lines.append(f"- **Ошибка:** {dumped['error']}{code}")
    for key, label in (
        ("title", "Title"),
        ("description", "Meta description"),
        ("h1", "H1"),
        ("summary", "Резюме"),
    ):
        value = dumped.get(key)
        if value:
            lines.append(f"- **{label}:** {value}")
    plan = dumped.get("content_plan")
    if isinstance(plan, dict):
        lines.extend(["", "## Контент-план", "", f"### {plan.get('h1') or ''}"])
        for section in plan.get("sections") or []:
            if not isinstance(section, dict):
                continue
            lines.append(f"#### {section.get('h2') or ''}")
            lines.extend(f"- {point}" for point in section.get("points") or [])
        lsi = plan.get("lsi") or []
        if lsi:
            lines.append(f"- LSI: {', '.join(str(item) for item in lsi)}")
        if plan.get("notes"):
            lines.append(f"- Заметки: {plan['notes']}")
    strategy = dumped.get("keyword_strategy")
    if isinstance(strategy, dict):
        lines.extend(["", "## Ключевая стратегия", "", f"- Главный ключ: {strategy.get('primary') or '—'}"])
        for key, label in (
            ("secondary", "Второстепенные"),
            ("long_tail", "Длинный хвост"),
        ):
            values = [str(item) for item in strategy.get(key) or []]
            if values:
                lines.append(f"- {label}: {', '.join(values)}")
        for item in strategy.get("excluded") or []:
            if isinstance(item, dict):
                lines.append(f"- Исключено: {item.get('keyword')} — {item.get('reason')}")
    cluster_plan = dumped.get("cluster_plan") or []
    if cluster_plan:
        lines.extend(["", "## План страниц", ""])
        for item in cluster_plan:
            if not isinstance(item, dict):
                continue
            lines.append(
                f"- {item.get('cluster_id')}: `{item.get('target_url_hint')}` "
                f"({item.get('page_type')}, {item.get('priority')}) — {item.get('rationale')}"
            )
    quick_wins = [str(item) for item in dumped.get("quick_wins") or []]
    if quick_wins:
        lines.extend(["", "## Быстрые улучшения", ""])
        lines.extend(f"- {item}" for item in quick_wins)
    insights = dumped.get("competitor_insights") or []
    if insights:
        lines.extend(["", "## Конкуренты", ""])
        for item in insights:
            if not isinstance(item, dict):
                continue
            lines.append(f"### {item.get('domain')}")
            for key, label in (
                ("strengths", "Сильные стороны"),
                ("weaknesses", "Слабые места"),
                ("take", "Взять"),
                ("avoid", "Избегать"),
                ("title_suggestion", "Title"),
                ("description_suggestion", "Description"),
            ):
                if item.get(key):
                    lines.append(f"- {label}: {item[key]}")
            lines.append("")
    opportunity_plan = dumped.get("opportunity_plan") or []
    if opportunity_plan:
        lines.extend(["", "## Свободный спрос", ""])
        for item in opportunity_plan:
            if not isinstance(item, dict):
                continue
            volume = item.get("volume") if item.get("volume") is not None else "—"
            difficulty = item.get("difficulty") if item.get("difficulty") is not None else "—"
            cluster = item.get("target_cluster_id") or "—"
            lines.append(
                f"- {item.get('keyword')} (объём {volume}, сложность {difficulty}): "
                f"{item.get('action')} → кластер {cluster} — {item.get('rationale')}"
            )
    return "\n".join(lines)
