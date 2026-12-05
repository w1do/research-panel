"""Builders for monitoring snapshots used directly in tests."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.models.enums import RunKind, RunStatus, TriggeredBy
from research_panel.models.run import Run
from research_panel.models.snapshot import Snapshot


def domain_entry(
    domain: str,
    *,
    position: int | None = None,
    url: str | None = None,
    title: str | None = None,
    description: str | None = None,
    meta_title: str | None = None,
    meta_description: str | None = None,
    h1: str | None = None,
    keywords: list[dict[str, Any]] | None = None,
    traffic: float | None = None,
    visibility: float | None = None,
    is_registry: bool = False,
) -> dict[str, Any]:
    """Build a competitor or own entry of a snapshot."""
    keyword_items = keywords or []
    return {
        "domain": domain,
        "url": url or f"https://{domain}",
        "position": position,
        "in_serp": position is not None,
        "is_registry": is_registry,
        "title": title,
        "description": description,
        "meta": {
            "title": meta_title,
            "description": meta_description,
            "h1": h1,
            "canonical": None,
            "error": None,
        },
        "keywords": keyword_items,
        "keywords_count": len(keyword_items),
        "traffic": traffic,
        "visibility": visibility if visibility is not None else 0.0,
    }


def serp_item(
    domain: str,
    position: int,
    *,
    title: str | None = None,
    url: str | None = None,
) -> dict[str, Any]:
    """Build one SERP organic item."""
    return {
        "position": position,
        "url": url or f"https://{domain}/",
        "domain": domain,
        "title": title or f"{domain} title",
        "description": f"{domain} description",
    }


def union_item(
    keyword: str,
    *,
    volume: int | None = None,
    best_position: int | None = None,
    covered_by: list[tuple[str, int | None]] | None = None,
) -> dict[str, Any]:
    """Build one keywords_union item."""
    coverage = covered_by or []
    return {
        "keyword": keyword,
        "volume": volume,
        "competitors_count": len(coverage),
        "best_position": best_position,
        "covered_by": [{"domain": domain, "position": position} for domain, position in coverage],
    }


def snapshot_data(
    *,
    query: str = "пластиковые окна",
    competitors: list[dict[str, Any]] | None = None,
    own: dict[str, Any] | None = None,
    serp: list[dict[str, Any]] | None = None,
    union: list[dict[str, Any]] | None = None,
    engine: str = "google",
) -> dict[str, Any]:
    """Build a snapshot data payload."""
    return {
        "params": {
            "engine": engine,
            "region": {"code": "msk", "label": "Москва"},
            "device": "desktop",
            "language": "ru",
            "query": query,
        },
        "serp": {
            "organic": serp or [],
            "paa": [],
            "related_searches": [],
            "suggestions": [],
        },
        "competitors": competitors or [],
        "missed": [],
        "related": {"questions": [], "searches": [], "suggestions": []},
        "own": own,
        "keywords_union": union or [],
        "keysso_dashboard": None,
    }


async def insert_run(
    session: AsyncSession,
    *,
    project_id: int,
    status: RunStatus = RunStatus.SUCCESS,
    kind: RunKind = RunKind.RESEARCH,
    query_id: int | None = None,
    created_at: datetime | None = None,
    started_at: datetime | None = None,
    finished_at: datetime | None = None,
    triggered_by: TriggeredBy = TriggeredBy.UI,
    error: str | None = None,
    force_refresh: bool = False,
) -> Run:
    """Insert a run with explicit timestamps."""
    run = Run(
        project_id=project_id,
        status=status,
        kind=kind,
        query_id=query_id,
        triggered_by=triggered_by,
        error=error,
        force_refresh=force_refresh,
    )
    if created_at is not None:
        run.created_at = created_at
    run.started_at = started_at
    run.finished_at = finished_at
    session.add(run)
    await session.flush()
    return run


async def insert_snapshot(
    session: AsyncSession,
    run: Run,
    data: dict[str, Any],
    *,
    created_at: datetime | None = None,
    diff: dict[str, Any] | None = None,
    source_statuses: dict[str, Any] | None = None,
) -> Snapshot:
    """Insert a snapshot for a run."""
    snapshot = Snapshot(
        run_id=run.id,
        project_id=run.project_id,
        data=data,
        diff=diff,
        source_statuses=source_statuses or {"serpapi": {"status": "success", "error": None, "items": 1}},
    )
    if created_at is not None:
        snapshot.created_at = created_at
    session.add(snapshot)
    await session.flush()
    return snapshot
