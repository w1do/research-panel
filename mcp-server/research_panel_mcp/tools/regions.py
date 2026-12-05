"""Region catalogue tool."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP
from research_panel.schemas.meta import RegionRead
from research_panel.services.regions import list_regions as load_regions

from research_panel_mcp.runtime import ToolRuntime


def register(mcp: FastMCP, runtime: ToolRuntime) -> None:
    """Attach the region catalogue tool to the MCP server."""

    @mcp.tool()
    async def list_regions() -> list[dict[str, Any]]:
        """Вернуть каталог поддерживаемых регионов.

        Каждый регион содержит code, label, country и параметры Google,
        Yandex, Keys.so и SemRush. Используй code или label в поле region при
        create_project/update_project; без региона проект считается московским.
        """
        regions: list[dict[str, Any]] = [
            RegionRead.model_validate(region).model_dump(mode="json") for region in load_regions()
        ]
        return regions
