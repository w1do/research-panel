"""Service factory shared by the API and the MCP server."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.core.config import Settings
from research_panel.modules.service import ModuleService
from research_panel.providers.registry import ProviderFactory
from research_panel.services.brief import BriefService
from research_panel.services.competitor import CompetitorService
from research_panel.services.competitor_discovery_service import CompetitorDiscoveryService
from research_panel.services.dispatch_protocol import RunDispatcher
from research_panel.services.monitoring import MonitoringService
from research_panel.services.project import ProjectService
from research_panel.services.query import QueryService
from research_panel.services.recommendation import RecommendationService
from research_panel.services.research import ResearchService
from research_panel.services.run import RunService
from research_panel.services.semrush_insights import SemRushInsightsService
from research_panel.services.service_config import ServiceConfigService
from research_panel.services.settings import SettingsService
from research_panel.services.spend import SpendService


@dataclass(frozen=True)
class Services:
    """Domain services bound to one session."""

    configs: ServiceConfigService
    projects: ProjectService
    queries: QueryService
    competitors: CompetitorService
    research: ResearchService
    runs: RunService
    recommendations: RecommendationService
    monitoring: MonitoringService
    settings: SettingsService
    modules: ModuleService
    briefs: BriefService
    discoveries: CompetitorDiscoveryService
    semrush: SemRushInsightsService
    spend: SpendService


def build_services(
    session: AsyncSession,
    settings: Settings,
    *,
    dispatcher: RunDispatcher | None = None,
    provider_factory: ProviderFactory | None = None,
) -> Services:
    """Build the service set for one unit of work."""
    return Services(
        configs=ServiceConfigService(session, settings),
        projects=ProjectService(session),
        queries=QueryService(session),
        competitors=CompetitorService(session),
        research=ResearchService(
            session,
            settings,
            provider_factory=provider_factory,
            dispatcher=dispatcher,
        ),
        runs=RunService(session, settings),
        recommendations=RecommendationService(session, settings),
        monitoring=MonitoringService(
            session,
            settings,
            dispatcher=dispatcher,
            provider_factory=provider_factory,
        ),
        settings=SettingsService(session, settings),
        modules=ModuleService(session, settings),
        briefs=BriefService(session, settings, dispatcher=dispatcher),
        discoveries=CompetitorDiscoveryService(
            session,
            settings,
            dispatcher=dispatcher,
            provider_factory=provider_factory,
        ),
        semrush=SemRushInsightsService(
            session,
            settings,
            provider_factory=provider_factory,
        ),
        spend=SpendService(session),
    )
