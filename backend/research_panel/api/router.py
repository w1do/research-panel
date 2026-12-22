"""Aggregate API router."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from research_panel.api import (
    auth,
    briefs,
    health,
    meta,
    modules,
    monitoring,
    projects,
    research,
    runs,
    semrush,
    spend,
)
from research_panel.api import settings as settings_api
from research_panel.api.deps import get_current_admin

protected = APIRouter(dependencies=[Depends(get_current_admin)])
protected.include_router(projects.router)
protected.include_router(research.router)
protected.include_router(runs.router)
protected.include_router(monitoring.router)
protected.include_router(briefs.router)
protected.include_router(settings_api.router)
protected.include_router(modules.router)
protected.include_router(spend.router)
protected.include_router(meta.router)
protected.include_router(semrush.router)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(protected)
