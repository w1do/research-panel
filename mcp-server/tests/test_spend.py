"""Provider spend MCP tool."""

from __future__ import annotations

from research_panel.core.db import Database
from research_panel.models.provider_spend import ProviderSpend
from research_panel.services.spend import period_start

from tests.conftest import call_tool, mcp_client


async def test_get_spend_summary(
    server_url: str,
    database: Database,
) -> None:
    async with database.session() as session:
        session.add(
            ProviderSpend(
                provider="serpapi",
                period_start=period_start(),
                requests=2,
                credits=3.5,
                projects={"0": {"requests": 2, "credits": 3.5}},
                operations={"search": {"requests": 2, "credits": 3.5}},
            )
        )
        await session.commit()

    async with mcp_client(server_url) as session:
        result = await call_tool(session, "get_spend_summary", {})

    assert result["period"] == period_start().strftime("%Y-%m")
    serpapi = next(item for item in result["providers"] if item["provider"] == "serpapi")
    assert serpapi["requests"] == 2
    assert serpapi["credits"] == 3.5
