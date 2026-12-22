"""Read access to research runs."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.core.config import Settings
from research_panel.core.exceptions import NotFound
from research_panel.models.enums import RunKind
from research_panel.repositories.project import ProjectRepository
from research_panel.repositories.recommendation import RecommendationRepository
from research_panel.repositories.run import RunRepository
from research_panel.repositories.semrush import KeywordMetricRepository, SemrushInsightRepository
from research_panel.repositories.snapshot import SnapshotRepository
from research_panel.schemas.analysis import RunAnalysis
from research_panel.schemas.run import RunDetail, RunSummary
from research_panel.services.run_views import (
    insights_by_domain,
    to_run_analysis,
    to_run_detail,
    to_run_summary,
)
from research_panel.services.semrush_insights import keyword_metrics_payload


class RunService:
    """Reads runs and assembles their details."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._settings = settings
        self._projects = ProjectRepository(session)
        self._runs = RunRepository(session)
        self._snapshots = SnapshotRepository(session)
        self._recommendations = RecommendationRepository(session)
        self._keyword_metrics = KeywordMetricRepository(session)
        self._insights = SemrushInsightRepository(session)

    async def list_runs(
        self,
        project_id: int,
        *,
        kind: RunKind | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[RunSummary]:
        """List project runs, newest first."""
        project = await self._projects.get(project_id)
        if project is None:
            message = "Проект не найден"
            raise NotFound(message)
        rows = await self._runs.list_by_project(
            project_id,
            kind=kind.value if kind is not None else None,
            limit=limit,
            offset=offset,
        )
        return [to_run_summary(run, query_text) for run, query_text in rows]

    async def get_detail(self, run_id: int) -> RunDetail:
        """Return a run with its snapshot, competitors and recommendation."""
        found = await self._runs.get_with_query(run_id)
        if found is None:
            message = "Прогон не найден"
            raise NotFound(message)
        run, query_text = found
        snapshot = await self._snapshots.get_by_run(run.id)
        recommendation = await self._recommendations.latest_by_run(run.id)
        recommendations_count = await self._recommendations.count_by_run(run.id)
        successful = await self._recommendations.latest_successful_by_project(run.project_id)
        return to_run_detail(
            run,
            query_text,
            snapshot,
            recommendation,
            recommendations_count,
            insights_by_domain(successful),
        )

    async def get_analysis(self, run_id: int) -> RunAnalysis:
        """Return the deterministic keyword analysis of the run snapshot."""
        found = await self._runs.get_with_query(run_id)
        if found is None:
            message = "Прогон не найден"
            raise NotFound(message)
        run, query_text = found
        snapshot = await self._snapshots.get_by_run(run.id)
        data: Mapping[str, Any] = snapshot.data if snapshot is not None else {}
        metrics = keyword_metrics_payload(await self._keyword_metrics.list_by_project(run.project_id))
        serp_rows = await self._insights.list_by_kind(run.project_id, "serp_results")
        serp_insights = [dict(row.payload) for row in serp_rows if isinstance(row.payload, Mapping)]
        return to_run_analysis(
            data,
            query_fallback=query_text,
            keyword_metrics=metrics or None,
            serp_insights=serp_insights or None,
        )
