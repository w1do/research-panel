"""Staged research pipeline: demand, serp, competitors and final steps."""

from __future__ import annotations

from typing import Any

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.models.enums import Actor, RunKind, RunStatus
from research_panel.providers.base import DemandKeyword, ProviderError, ProviderKind
from research_panel.repositories.run import RunRepository
from research_panel.repositories.snapshot import SnapshotRepository
from research_panel.schemas.research import ResearchRequest
from research_panel.services.research import ResearchService
from tests.fakes import FakeFactory
from tests.scenario import prepare_project, provider_set, run_research

STAGE_KEYS = {"name", "source", "status", "items", "duration_ms", "notes"}
DEMAND_KEYS = {
    "keyword",
    "volume",
    "source",
    "difficulty",
    "cpc",
    "competition",
    "results",
    "serp_intent",
    "intents",
    "position_previous",
    "position_change",
    "serp_features",
    "trends",
    "traffic",
    "paa",
    "ai_overview",
}


async def _snapshot(database: Database, run_id: int) -> dict[str, Any]:
    async with database.session() as session:
        snapshot = await SnapshotRepository(session).get_by_run(run_id)
    assert snapshot is not None
    return snapshot.data


async def test_pipeline_stages_are_sequential(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    providers.semrush.fullsearch = [DemandKeyword("пластиковые окна под ключ", 4000, "semrush")]

    run_id = await run_research(database, settings, project_id, providers)
    data = await _snapshot(database, run_id)

    pipeline = data["pipeline"]
    assert [stage["name"] for stage in pipeline] == ["demand", "serp", "competitors", "final"]
    for stage in pipeline:
        assert set(stage) == STAGE_KEYS
        assert stage["status"] in {"success", "empty", "error", "partial"}
    assert "сиды: пластиковые окна" in pipeline[0]["notes"]

    demand = data["demand"]
    assert demand
    assert all(set(row) == DEMAND_KEYS for row in demand)
    sources = {row["source"] for row in demand}
    assert {
        "semrush_fullsearch",
        "semrush_related",
        "semrush_questions",
        "keysso_similar",
        "serp_suggest",
    } <= sources


async def test_demand_uses_settings_limits_and_short_head(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(
        database,
        settings,
        project_kwargs={"queries": ["ии агенты для бизнеса"], "main_query": "ии агенты для бизнеса"},
    )
    providers, _ = provider_set()
    providers.semrush.fullsearch = [DemandKeyword("ии агенты", 5000, "semrush")]

    await run_research(database, settings, project_id, providers)

    assert providers.semrush.phrases[0] == "ии агенты для бизнеса"
    assert "ии агенты" in providers.semrush.phrases
    assert settings.research_demand_fullsearch_limit in providers.semrush.limits


async def test_demand_adds_short_heads_from_settings(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(
        database,
        settings,
        project_kwargs={
            "queries": ["купить пластиковые окна в москве"],
            "main_query": "купить пластиковые окна в москве",
        },
    )
    providers, _ = provider_set()
    custom = settings.model_copy(update={"research_demand_head_count": 2})

    await run_research(database, custom, project_id, providers)

    assert providers.semrush.phrases[:3] == [
        "купить пластиковые окна в москве",
        "купить пластиковые",
        "купить пластиковые окна",
    ]


async def test_demand_adds_synonym_seeds_for_topic(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(
        database,
        settings,
        project_kwargs={"queries": ["ии агенты для бизнеса"], "main_query": "ии агенты для бизнеса"},
    )
    providers, _ = provider_set()
    providers.semrush.fullsearch = [DemandKeyword("нейросеть для бизнеса", 0, "semrush")]

    await run_research(database, settings, project_id, providers)

    assert providers.semrush.phrases[:3] == [
        "ии агенты для бизнеса",
        "ии агенты",
        "нейросети для бизнеса",
    ]
    assert all(limit in {100, 300, 150, 50} for limit in providers.semrush.limits)
    assert 100 in providers.semrush.limits


async def test_topic_synonyms_setting_adds_seeds(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(
        database,
        settings,
        project_kwargs={"queries": ["пластиковые окна для дачи"], "main_query": "пластиковые окна для дачи"},
    )
    providers, _ = provider_set()
    custom = settings.model_copy(
        update={
            "research_demand_synonym_seed_count": 4,
            "research_topic_synonyms_extra": {"окна": ["окна в деревянный дом"]},
        }
    )

    await run_research(database, custom, project_id, providers)

    assert "пластиковые окна в деревянный дом для дачи" in providers.semrush.phrases


async def test_serp_searches_seed_and_top_demand(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    providers.semrush.fullsearch = [
        DemandKeyword("окна пвх дешево", 100, "semrush"),
        DemandKeyword("окна пвх купить", 90000, "semrush"),
    ]
    custom = settings.model_copy(update={"research_serp_extra_queries": 1})

    run_id = await run_research(database, custom, project_id, providers)
    data = await _snapshot(database, run_id)

    assert providers.serpapi.queries == ["пластиковые окна", "окна пвх купить"]
    assert data["serp"]["queries"] == ["пластиковые окна", "окна пвх купить"]


async def test_serp_extra_queries_can_be_disabled(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    providers.semrush.fullsearch = [DemandKeyword("окна пвх купить", 90000, "semrush")]
    custom = settings.model_copy(update={"research_serp_extra_queries": 0})

    run_id = await run_research(database, custom, project_id, providers)
    data = await _snapshot(database, run_id)

    assert providers.serpapi.queries == ["пластиковые окна"]
    assert data["serp"]["queries"] == ["пластиковые окна"]


async def test_monitoring_does_not_spend_broad_match_budget(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    providers.semrush.fullsearch = [DemandKeyword("окна пвх купить", 90000, "semrush")]

    async with database.session() as session:
        service = ResearchService(session, settings, provider_factory=FakeFactory(providers))
        summary = await service.start_research(
            project_id,
            ResearchRequest(),
            actor=Actor.UI,
            kind=RunKind.MONITORING,
        )
        await service.execute_run(summary.id)

    data = await _snapshot(database, summary.id)

    assert providers.semrush.phrases == []
    assert sorted(providers.semrush.limits) == [20, 30]
    assert providers.serpapi.queries == ["пластиковые окна"]
    assert "broad match не запрашивается" in data["pipeline"][0]["notes"]


async def test_semrush_failure_keeps_serp_demand(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    assert providers.semrush is not None
    providers.semrush.error = ProviderError(ProviderKind.AUTH, "sem down", provider="semrush")

    run_id = await run_research(database, settings, project_id, providers)
    async with database.session() as session:
        run = await RunRepository(session).get(run_id)
    data = await _snapshot(database, run_id)

    assert run is not None
    assert run.status is RunStatus.PARTIAL
    sources = {row["source"] for row in data["demand"]}
    assert "semrush_fullsearch" not in sources
    assert {"serp_suggest", "keysso_similar"} <= sources
    assert data["serp"]["organic"]
    assert data["pipeline"][0]["status"] == "partial"
    async with database.session() as session:
        snapshot = await SnapshotRepository(session).get_by_run(run_id)
    assert snapshot is not None
    assert snapshot.source_statuses["semrush"]["status"] == "error"


async def test_snapshot_analysis_exposes_pipeline_and_opportunities(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    providers.semrush.fullsearch = [DemandKeyword("пластиковые окна для дачи", 900, "semrush")]

    run_id = await run_research(database, settings, project_id, providers)
    data = await _snapshot(database, run_id)

    analysis = data["analysis"]
    assert [stage["name"] for stage in analysis["pipeline"]] == [
        "demand",
        "serp",
        "competitors",
        "final",
    ]
    opportunities = {item["keyword"] for item in analysis["opportunities"]}
    assert "пластиковые окна для дачи" in opportunities
    assert analysis["summary"]["untapped_count"] == len(analysis["opportunities"])


async def test_v4_demand_fields_reach_snapshot_and_analysis(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(
        database,
        settings,
        project_kwargs={
            "queries": ["пластиковые окна"],
            "main_query": "пластиковые окна",
            "site_url": "https://own.ru",
        },
    )
    providers, _ = provider_set()
    providers.semrush.fullsearch = [
        DemandKeyword(
            "пластиковые окна под ключ",
            3000,
            "semrush",
            difficulty=41,
            intents=["commercial"],
            position_previous=5,
            serp_features=["people_also_ask", "ai_overview"],
            trends=[10, 20, 30],
            traffic=120,
            paa=True,
            ai_overview=True,
        )
    ]
    run_id = await run_research(database, settings, project_id, providers)
    data = await _snapshot(database, run_id)

    demand_row = next(row for row in data["demand"] if row["keyword"] == "пластиковые окна под ключ")
    assert demand_row["intents"] == ["commercial"]
    assert demand_row["position_previous"] == 5
    assert demand_row["serp_features"] == ["people_also_ask", "ai_overview"]
    assert demand_row["trends"] == [10, 20, 30]
    assert demand_row["traffic"] == 120
    assert demand_row["paa"] is True
    assert demand_row["ai_overview"] is True

    keyword = next(
        item for item in data["analysis"]["keywords"] if item["keyword"] == "пластиковые окна под ключ"
    )
    assert keyword["intents"] == ["commercial"]
    assert keyword["position_previous"] == 5
    assert keyword["serp_features"] == ["people_also_ask", "ai_overview"]
    assert keyword["trends"] == [10, 20, 30]
    assert keyword["traffic"] == 120

    patterns = data["analysis"]["serp_patterns"]
    assert "people_also_ask" in patterns["serp_features"]
    assert "ai_overview" in patterns["serp_features"]
    assert patterns["paa_present"] is True
    assert patterns["ai_overview_present"] is True
    assert data["semrush"]["serp_features"] == patterns["serp_features"]
    assert data["semrush"]["paa_present"] is True
    assert data["semrush"]["ai_overview_present"] is True
