"""Provider spend summary tool."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

from research_panel_mcp.runtime import ToolRuntime
from research_panel_mcp.tools.common import domain_errors


def register(mcp: FastMCP, runtime: ToolRuntime) -> None:
    """Attach the spend summary tool to the MCP server."""

    @mcp.tool()
    async def get_spend_summary(period: str | None = None) -> dict[str, Any]:
        """Показать расходы провайдеров за месяц.

        period — YYYY-MM; без значения берётся текущий календарный месяц UTC.
        В ответе requests, credits, limit, percent и state по SerpAPI, Keys.so,
        SemRush и LLM, а также разбивка по проектам и операциям. Вызывай перед
        тяжёлым ресерчем, чтобы увидеть приближение к лимиту.
        """
        with domain_errors():
            async with runtime.services() as services:
                summary = await services.spend.summary(
                    __import__("research_panel.services.spend", fromlist=["validate_period"]).validate_period(
                        period
                    )
                )
                payload = {
                    "period": summary.period,
                    "warn_percent": summary.warn_percent,
                    "providers": summary.providers,
                }
        return payload
