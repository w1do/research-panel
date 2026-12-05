"""Persistence of metric points."""

from __future__ import annotations

from collections.abc import Sequence

from research_panel.models.metric import Metric
from research_panel.repositories.base import BaseRepository


class MetricRepository(BaseRepository):
    """Appends metric points to the ``metrics`` table."""

    async def create_many(self, metrics: Sequence[Metric]) -> Sequence[Metric]:
        self._session.add_all(metrics)
        await self.flush()
        return metrics
