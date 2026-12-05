"""Dispatcher protocol shared by services and the API layer."""

from __future__ import annotations

from typing import Protocol


class RunDispatcher(Protocol):
    """Queues research and recommendation work."""

    async def dispatch_run(self, run_id: int) -> None: ...

    async def dispatch_recommendation(self, run_id: int) -> None: ...

    async def dispatch_brief(self, brief_id: int) -> None: ...

    async def dispatch_competitor_discovery(self, discovery_id: int) -> None: ...
