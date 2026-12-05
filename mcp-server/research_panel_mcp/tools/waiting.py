"""Waiting for a research run to reach a terminal state."""

from __future__ import annotations

import asyncio
import time

from research_panel.core.exceptions import NotFound
from research_panel.models.enums import ContentBriefStatus, DiscoveryStatus, RunStatus
from research_panel.repositories.run import RunRepository
from research_panel.schemas.brief import ContentBriefRead
from research_panel.schemas.competitor_discovery import CompetitorDiscoveryDetail
from research_panel.schemas.run import RunSummary
from research_panel.services.run_views import to_run_summary

from research_panel_mcp.runtime import ToolRuntime

TERMINAL_STATUSES = frozenset({RunStatus.SUCCESS, RunStatus.PARTIAL, RunStatus.ERROR})
BRIEF_TERMINAL_STATUSES = frozenset({ContentBriefStatus.SUCCESS, ContentBriefStatus.ERROR})
DISCOVERY_TERMINAL_STATUSES = frozenset(
    {DiscoveryStatus.SUCCESS, DiscoveryStatus.PARTIAL, DiscoveryStatus.ERROR}
)
MAX_TIMEOUT_SECONDS = 900.0
MIN_POLL_SECONDS = 1.0


async def load_run_summary(runtime: ToolRuntime, run_id: int) -> RunSummary:
    """Read a light run card without loading the snapshot payload."""
    async with runtime.database.session() as session:
        found = await RunRepository(session).get_with_query(run_id)
    if found is None:
        message = "Прогон не найден"
        raise NotFound(message)
    return to_run_summary(*found)


async def wait_for_run(
    runtime: ToolRuntime,
    run_id: int,
    *,
    timeout_seconds: float,
    poll_seconds: float,
) -> tuple[RunSummary, bool]:
    """Poll a run until it finishes and return the card with a timeout flag."""
    timeout = max(0.0, min(float(timeout_seconds), MAX_TIMEOUT_SECONDS))
    poll = max(float(poll_seconds), MIN_POLL_SECONDS)
    deadline = time.monotonic() + timeout
    while True:
        summary = await load_run_summary(runtime, run_id)
        if summary.status in TERMINAL_STATUSES:
            return summary, False
        if time.monotonic() >= deadline:
            return summary, True
        await asyncio.sleep(poll)


async def wait_for_brief(
    runtime: ToolRuntime,
    brief_id: int,
    *,
    timeout_seconds: float,
    poll_seconds: float,
) -> tuple[ContentBriefRead, bool]:
    """Poll a content brief until generation finishes and return it with a timeout flag."""
    timeout = max(0.0, min(float(timeout_seconds), MAX_TIMEOUT_SECONDS))
    poll = max(float(poll_seconds), MIN_POLL_SECONDS)
    deadline = time.monotonic() + timeout
    while True:
        async with runtime.services() as services:
            brief = await services.briefs.get(brief_id)
        if brief.status in BRIEF_TERMINAL_STATUSES:
            return brief, False
        if time.monotonic() >= deadline:
            return brief, True
        await asyncio.sleep(poll)


async def wait_for_discovery(
    runtime: ToolRuntime,
    project_id: int,
    discovery_id: int,
    *,
    timeout_seconds: float,
    poll_seconds: float,
) -> tuple[CompetitorDiscoveryDetail, bool]:
    """Poll a competitor discovery until it finishes and return it with a timeout flag."""
    timeout = max(0.0, min(float(timeout_seconds), MAX_TIMEOUT_SECONDS))
    poll = max(float(poll_seconds), MIN_POLL_SECONDS)
    deadline = time.monotonic() + timeout
    while True:
        async with runtime.services() as services:
            discovery = await services.discoveries.get(project_id, discovery_id)
        if discovery.status in DISCOVERY_TERMINAL_STATUSES:
            return discovery, False
        if time.monotonic() >= deadline:
            return discovery, True
        await asyncio.sleep(poll)
