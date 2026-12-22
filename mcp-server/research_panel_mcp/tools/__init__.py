"""Tool modules attached to the MCP server.

Add a new module by importing it here and appending its ``register`` callable
to :data:`REGISTRARS`.
"""

from __future__ import annotations

from collections.abc import Callable

from mcp.server.fastmcp import FastMCP

from research_panel_mcp.runtime import ToolRuntime
from research_panel_mcp.tools import (
    analysis,
    briefs,
    competitors,
    discovery,
    modules,
    monitoring,
    projects,
    queries,
    recommendations,
    regions,
    reports,
    research,
    runs,
    semrush,
    settings,
    spend,
)

Registrar = Callable[[FastMCP, ToolRuntime], None]

REGISTRARS: tuple[Registrar, ...] = (
    analysis.register,
    briefs.register,
    projects.register,
    queries.register,
    competitors.register,
    discovery.register,
    modules.register,
    monitoring.register,
    research.register,
    runs.register,
    recommendations.register,
    reports.register,
    regions.register,
    semrush.register,
    settings.register,
    spend.register,
)


def register_modules(mcp: FastMCP, runtime: ToolRuntime) -> None:
    """Attach every tool module to the server."""
    for register in REGISTRARS:
        register(mcp, runtime)
