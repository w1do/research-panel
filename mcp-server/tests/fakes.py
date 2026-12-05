"""Dispatcher fake used by the MCP tests instead of backend test helpers."""

from __future__ import annotations

from collections.abc import Awaitable, Callable


class FakeDispatcher:
    """Records queued work without executing it."""

    def __init__(self) -> None:
        self.dispatched_runs: list[int] = []
        self.dispatched_recommendations: list[int] = []
        self.dispatched_briefs: list[int] = []
        self.dispatched_discoveries: list[int] = []
        self.brief_hook: Callable[[int], Awaitable[None]] | None = None
        self.discovery_hook: Callable[[int], Awaitable[None]] | None = None

    def reset(self) -> None:
        """Forget everything recorded by the previous test."""
        self.dispatched_runs.clear()
        self.dispatched_recommendations.clear()
        self.dispatched_briefs.clear()
        self.dispatched_discoveries.clear()
        self.brief_hook = None
        self.discovery_hook = None

    async def dispatch_run(self, run_id: int) -> None:
        self.dispatched_runs.append(run_id)

    async def dispatch_recommendation(self, run_id: int) -> None:
        self.dispatched_recommendations.append(run_id)

    async def dispatch_brief(self, brief_id: int) -> None:
        self.dispatched_briefs.append(brief_id)
        if self.brief_hook is not None:
            await self.brief_hook(brief_id)

    async def dispatch_competitor_discovery(self, discovery_id: int) -> None:
        self.dispatched_discoveries.append(discovery_id)
        if self.discovery_hook is not None:
            await self.discovery_hook(discovery_id)
