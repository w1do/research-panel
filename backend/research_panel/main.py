"""ASGI entry point used by uvicorn."""

from __future__ import annotations

from research_panel import __version__
from research_panel.app import create_app

__all__ = ["__version__", "app", "create_app"]

app = create_app()
