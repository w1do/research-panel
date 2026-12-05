"""Console entry point of the MCP server."""

from __future__ import annotations

import uvicorn

from research_panel_mcp.calls import configure_call_logging
from research_panel_mcp.config import McpConfig
from research_panel_mcp.server import create_app


def main() -> None:
    """Run the MCP server with the streamable HTTP transport."""
    configure_call_logging()
    config = McpConfig.from_env()
    uvicorn.run(create_app(config), host=config.host, port=config.port)


if __name__ == "__main__":
    main()
