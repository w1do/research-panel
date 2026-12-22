"""ResearchService scenarios with fake providers."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import select

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.core.exceptions import Conflict, SpendLimitExceeded, ValidationFailed
from research_panel.models.enums import (
    Actor,
    RecommendationStatus,
    RunStatus,
    ServiceName,
)
from research_panel.models.metric import Metric
from research_panel.models.recommendation import Recommendation
from research_panel.models.run import Run
from research_panel.models.snapshot import Snapshot
from research_panel.providers.base import (
    DomainKeyword,
    PageMeta,
    ProviderError,
    ProviderKind,
)
from research_panel.providers.llm import LlmModelNotFoundError
from research_panel.providers.registry import ProviderSet
from research_panel.repositories.query import QueryRepository
from research_panel.repositories.run import RunRepository
from research_panel.repositories.service_setting import ServiceSettingRepository
from research_panel.repositories.snapshot import SnapshotRepository
from research_panel.schemas.research import ResearchRequest
from research_panel.services.recommendation import RecommendationService
from research_panel.services.research import ResearchService
from tests.fakes import FakeFactory, FakeLlm
from tests.scenario import llm_payload, prepare_project, provider_set, run_research


async def test_successful_run_stores_snapshot_metrics_and_recommendation(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, llm = provider_set()

    run_id = await run_research(database, settings, project_id, providers)

    async with database.session() as session:
        run = await RunRepository(session).get(run_id)
        snapshot = await SnapshotRepository(session).get_by_run(run_id)
        metrics = (
            (await session.execute(select(Metric).where(Metric.project_id == project_id))).scalars().all()
        )
        recommendations = (
            (await session.execute(select(Recommendation).where(Recommendation.run_id == run_id)))
            .scalars()
            .all()
        )

    assert run is not None
    assert run.status is RunStatus.SUCCESS
    assert run.error is None
    assert run.finished_at is not None
    assert snapshot is not None
    statuses = snapshot.source_statuses
    assert statuses["serpapi"]["status"] == "success"
    assert statuses["keysso"]["status"] == "success"
    assert statuses["semrush"]["status"] == "success"
    assert statuses["llm"]["status"] == "success"
    data = snapshot.data
    assert data["params"]["engine"] == "google"
    assert data["params"]["region"]["code"] == "msk"
    assert len(data["serp"]["organic"]) == 3
    assert [entry["domain"] for entry in data["competitors"]] == ["site1.ru", "site2.ru", "site3.ru"]
    assert data["competitors"][0]["meta"]["title"] == "Окна под ключ"
    assert data["missed"]
    assert data["related"]["suggestions"] == ["пластиковые окна москва"]
    metric_names = {metric.metric for metric in metrics}
    assert {"position", "keywords_count", "visibility"} <= metric_names
    assert "traffic" in metric_names
    assert len(recommendations) == 1
    assert recommendations[0].status is RecommendationStatus.SUCCESS
    assert recommendations[0].model == "test-model"
    assert llm.models == ["test-model"]
    assert "ТОП-10" in llm.prompts[0]
    assert "Упущенные ключи" in llm.prompts[0]
    assert "Детерминированный анализ:" in llm.prompts[0]
    assert "Окна site1" in llm.prompts[0]
    assert "Описание site1" in llm.prompts[0]
    assert "Выдача:" in llm.prompts[0]
    assert "cluster-1" in llm.prompts[0]
    assert "Что делают конкуренты:" in llm.prompts[0]
    assert "Упущенные ключи (gaps):" in llm.prompts[0]
    assert "Свободный спрос" in llm.prompts[0]
    assert "JSON-объект" in llm.prompts[0]


async def test_semrush_empty_result_keeps_run_successful(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set(semrush_empty=True)

    run_id = await run_research(database, settings, project_id, providers)

    async with database.session() as session:
        run = await RunRepository(session).get(run_id)
        snapshot = await SnapshotRepository(session).get_by_run(run_id)

    assert run is not None
    assert run.status is RunStatus.SUCCESS
    assert snapshot is not None
    assert snapshot.source_statuses["semrush"]["status"] == "empty"
    assert snapshot.source_statuses["keysso"]["status"] == "success"
    assert snapshot.data["competitors"]


async def test_keysso_timeout_makes_run_partial(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    timeout = ProviderError(
        ProviderKind.TIMEOUT,
        "keysso: превышено время ожидания",
        provider="keysso",
    )
    providers, _ = provider_set(keysso_error=timeout)

    run_id = await run_research(database, settings, project_id, providers)

    async with database.session() as session:
        run = await RunRepository(session).get(run_id)
        snapshot = await SnapshotRepository(session).get_by_run(run_id)

    assert run is not None
    assert run.status in (RunStatus.PARTIAL, RunStatus.ERROR)
    assert run.error is not None
    assert "keysso" in run.error
    assert snapshot is not None
    assert snapshot.source_statuses["keysso"]["status"] == "error"
    assert snapshot.source_statuses["semrush"]["status"] == "success"
    assert snapshot.data["competitors"]


async def test_invalid_llm_response_keeps_analytics(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set(llm_payload_override={"unexpected": "shape"})

    run_id = await run_research(database, settings, project_id, providers)

    async with database.session() as session:
        run = await RunRepository(session).get(run_id)
        snapshot = await SnapshotRepository(session).get_by_run(run_id)
        recommendation = (
            await session.execute(select(Recommendation).where(Recommendation.run_id == run_id))
        ).scalar_one()

    assert run is not None
    assert run.status is RunStatus.SUCCESS
    assert snapshot is not None
    assert snapshot.source_statuses["llm"]["status"] == "error"
    assert snapshot.data["competitors"]
    assert recommendation.status is RecommendationStatus.ERROR
    assert recommendation.error is not None
    assert recommendation.error_code == "invalid_response"
    assert "raw" in recommendation.payload


async def test_model_change_applies_without_restart(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    run_id = await run_research(database, settings, project_id, providers)

    async with database.session() as session:
        config_row = await ServiceSettingRepository(session).get_by_service(ServiceName.LLM)
        assert config_row is not None
        config_row.model = "new-model"
        await session.commit()

    llm = FakeLlm(payload=llm_payload())
    async with database.session() as session:
        await RecommendationService(session, settings).generate(run_id, llm=llm)

    async with database.session() as session:
        recommendations = (
            (
                await session.execute(
                    select(Recommendation).where(Recommendation.run_id == run_id).order_by(Recommendation.id)
                )
            )
            .scalars()
            .all()
        )

    assert [item.model for item in recommendations] == ["test-model", "new-model"]
    assert llm.models == ["new-model"]


async def test_no_configured_sources_returns_validation_failure(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings, with_services=False)
    providers, _ = provider_set()

    async with database.session() as session:
        service = ResearchService(session, settings, provider_factory=FakeFactory(providers))
        with pytest.raises(ValidationFailed) as error:
            await service.start_research(project_id, ResearchRequest(), actor=Actor.UI)

    assert error.value.code == "sources_not_configured"
    assert "Настройках" in error.value.message
    async with database.session() as session:
        runs = (await session.execute(select(Run))).scalars().all()
    assert runs == []


async def test_active_run_conflict(database: Database, settings: Settings) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()

    async with database.session() as session:
        service = ResearchService(session, settings, provider_factory=FakeFactory(providers))
        first = await service.start_research(project_id, ResearchRequest(), actor=Actor.UI)
        with pytest.raises(Conflict) as error:
            await service.start_research(project_id, ResearchRequest(), actor=Actor.UI)

    assert error.value.code == "run_in_progress"
    assert error.value.details == {"run_id": first.id}


async def test_retry_links_new_run_to_original(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    run_id = await run_research(database, settings, project_id, providers)

    async with database.session() as session:
        service = ResearchService(session, settings, provider_factory=FakeFactory(providers))
        retry_summary = await service.retry(run_id, actor=Actor.UI)

    async with database.session() as session:
        runs = (await session.execute(select(Run).order_by(Run.id))).scalars().all()

    assert len(runs) == 2
    assert retry_summary.parent_run_id == run_id
    assert runs[1].parent_run_id == run_id
    assert runs[1].status is RunStatus.PENDING


async def test_llm_disabled_marks_source_disabled(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    providers.llm = None

    run_id = await run_research(database, settings, project_id, providers)

    async with database.session() as session:
        snapshot = await SnapshotRepository(session).get_by_run(run_id)
        run = await RunRepository(session).get(run_id)

    assert snapshot is not None
    assert snapshot.source_statuses["llm"]["status"] == "disabled"
    assert run is not None
    assert run.status is RunStatus.SUCCESS


async def test_execute_run_is_idempotent(database: Database, settings: Settings) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    run_id = await run_research(database, settings, project_id, providers)

    async with database.session() as session:
        service = ResearchService(session, settings, provider_factory=FakeFactory(providers))
        await service.execute_run(run_id)
        snapshots = (await session.execute(select(Snapshot).where(Snapshot.run_id == run_id))).scalars().all()

    assert len(snapshots) == 1


async def test_mobile_device_uses_mobile_semrush_database(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings, project_kwargs={"device": "mobile"})
    providers, _ = provider_set()

    await run_research(database, settings, project_id, providers)

    assert providers.semrush is not None
    assert "mobile-ru" in providers.semrush.databases
    assert "mobile" in providers.semrush.devices


async def test_own_site_is_analysed(database: Database, settings: Settings) -> None:
    project_id = await prepare_project(
        database,
        settings,
        project_kwargs={"site_url": "https://own.ru"},
    )
    providers, _ = provider_set()
    assert providers.keysso is not None
    providers.keysso.organic["own.ru"] = [
        DomainKeyword("пластиковые окна", 2, 5000, "wordstat", "/", None, None, "keysso")
    ]
    assert providers.pages is not None
    providers.pages.metas["https://own.ru"] = PageMeta(
        url="https://own.ru",
        title="Наш сайт",
        description="Наше описание",
        h1="Мы",
    )

    run_id = await run_research(database, settings, project_id, providers)

    async with database.session() as session:
        snapshot = await SnapshotRepository(session).get_by_run(run_id)

    assert snapshot is not None
    own = snapshot.data["own"]
    assert own is not None
    assert own["domain"] == "own.ru"
    assert own["meta"]["title"] == "Наш сайт"
    assert own["keywords_count"] == 1
    assert [entry["domain"] for entry in snapshot.data["competitors"]] == [
        "site1.ru",
        "site2.ru",
        "site3.ru",
    ]


async def test_all_sources_failed_marks_run_error(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    assert providers.serpapi is not None
    assert providers.keysso is not None
    assert providers.semrush is not None
    providers.serpapi.error = ProviderError(ProviderKind.UNAVAILABLE, "serp down", provider="serpapi")
    providers.keysso.error = ProviderError(ProviderKind.TIMEOUT, "keys down", provider="keysso")
    providers.semrush.error = ProviderError(ProviderKind.AUTH, "sem down", provider="semrush")

    run_id = await run_research(database, settings, project_id, providers)

    async with database.session() as session:
        run = await RunRepository(session).get(run_id)
        snapshot = await SnapshotRepository(session).get_by_run(run_id)

    assert run is not None
    assert run.status is RunStatus.ERROR
    assert run.error is not None
    assert "serp down" in run.error
    assert "keys down" in run.error
    assert "sem down" in run.error
    assert snapshot is not None
    assert all(
        snapshot.source_statuses[name]["status"] == "error" for name in ("serpapi", "keysso", "semrush")
    )


async def test_force_refresh_disables_provider_cache(database: Database, settings: Settings) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()

    async with database.session() as session:
        factory = FakeFactory(providers)
        service = ResearchService(session, settings, provider_factory=factory)
        summary = await service.start_research(
            project_id,
            ResearchRequest(force_refresh=True),
            actor=Actor.UI,
        )
        await service.execute_run(summary.id)

    assert factory.use_cache_flags == [False]


async def test_retry_inherits_or_overrides_force_refresh(
    database: Database,
    settings: Settings,
) -> None:
    from tests.fakes import RecordingDispatcher
    from tests.monitoring_data import insert_run

    project_id = await prepare_project(database, settings)
    async with database.session() as session:
        query_id = (await QueryRepository(session).list_by_project(project_id))[0].id
        original = await insert_run(
            session,
            project_id=project_id,
            query_id=query_id,
            status=RunStatus.SUCCESS,
            force_refresh=True,
        )
        await session.commit()
    dispatcher = RecordingDispatcher()

    async with database.session() as session:
        service = ResearchService(session, settings, dispatcher=dispatcher)
        inherited = await service.retry(original.id, actor=Actor.UI)
        inherited_run = await RunRepository(session).get(inherited.id)
        assert inherited_run is not None
        assert inherited_run.force_refresh is True
        inherited_run.status = RunStatus.SUCCESS
        await session.commit()

    async with database.session() as session:
        service = ResearchService(session, settings, dispatcher=dispatcher)
        overridden = await service.retry(original.id, actor=Actor.UI, force_refresh=False)
        overridden_run = await RunRepository(session).get(overridden.id)
        assert overridden_run is not None
        assert overridden_run.force_refresh is False
        overridden_run.status = RunStatus.SUCCESS
        await session.commit()

    async with database.session() as session:
        service = ResearchService(session, settings, dispatcher=dispatcher)
        forced = await service.retry(overridden.id, actor=Actor.UI, force_refresh=True)
        forced_run = await RunRepository(session).get(forced.id)
        assert forced_run is not None
        assert forced_run.force_refresh is True


async def test_invalid_payload_is_repaired_with_validation_errors(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    run_id = await run_research(database, settings, project_id, providers)
    llm = FakeLlm(payloads=[{"unexpected": "shape"}, llm_payload()])

    async with database.session() as session:
        recommendation = await RecommendationService(session, settings).generate(run_id, llm=llm)

    assert recommendation.status is RecommendationStatus.SUCCESS
    assert len(llm.prompts) == 2
    assert "Ошибки схемы:" in llm.prompts[1]


async def test_recommendation_error_contains_provider_code(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    run_id = await run_research(database, settings, project_id, providers)
    failure = LlmModelNotFoundError(
        "Модель missing-model не найдена — выберите модель из списка /api/settings/services/llm/models",
        status_code=404,
    )
    llm = FakeLlm(error=failure)

    async with database.session() as session:
        recommendation = await RecommendationService(session, settings).generate(run_id, llm=llm)

    assert recommendation.status is RecommendationStatus.ERROR
    assert recommendation.error is not None
    assert recommendation.error.startswith("model_not_found HTTP 404:")
    assert "llm/models" in recommendation.error


async def test_recommendation_error_keeps_timeout_cause(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    run_id = await run_research(database, settings, project_id, providers)
    llm = FakeLlm(
        error=ProviderError(
            ProviderKind.TIMEOUT,
            "llm: ReadTimeout: read timeout",
            provider="llm",
        )
    )

    async with database.session() as session:
        recommendation = await RecommendationService(session, settings).generate(run_id, llm=llm)

    assert recommendation.status is RecommendationStatus.ERROR
    assert recommendation.error == "timeout: llm: ReadTimeout: read timeout"


def test_recommendation_payload_accepts_new_analysis_fields() -> None:
    from research_panel.schemas.recommendation import RecommendationPayload

    raw = llm_payload()
    raw["keyword_strategy"] = {
        "primary": "пластиковые окна",
        "secondary": ["окна пвх"],
        "long_tail": ["пластиковые окна под ключ"],
        "excluded": [{"keyword": "окна бесплатно", "reason": "нецелевой запрос"}],
    }
    raw["cluster_plan"] = [
        {
            "cluster_id": "cluster-1",
            "page_type": "service",
            "target_url_hint": "/uslugi/okna",
            "priority": "high",
            "rationale": "Основной спрос.",
        }
    ]
    raw["quick_wins"] = ["Добавить цены"]

    payload = RecommendationPayload.model_validate(raw)

    assert payload.keyword_strategy is not None
    assert payload.keyword_strategy.excluded[0].reason == "нецелевой запрос"
    assert payload.cluster_plan[0].cluster_id == "cluster-1"
    assert payload.quick_wins == ["Добавить цены"]


def test_old_recommendation_read_has_no_error_code() -> None:
    from datetime import UTC, datetime

    from research_panel.models.recommendation import Recommendation
    from research_panel.services.run_views import to_recommendation_read

    recommendation = Recommendation(
        run_id=1,
        project_id=1,
        model="deepseek-v4.1-flash",
        prompt="prompt",
        status=RecommendationStatus.SUCCESS,
        payload=llm_payload(),
        created_at=datetime.now(tz=UTC),
    )
    recommendation.id = 5

    read = to_recommendation_read(recommendation)

    assert read.error_code is None
    assert read.keyword_strategy is None
    assert read.cluster_plan == []
    assert read.quick_wins == []
    assert read.opportunity_plan == []

    recommendation.error = "model_not_found HTTP 404: Модель не найдена"
    recommendation.error_code = "model_not_found"
    read_with_error = to_recommendation_read(recommendation)
    assert read_with_error.error_code == "model_not_found"

    payload = llm_payload()
    payload["keyword_strategy"] = {
        "primary": "пластиковые окна",
        "secondary": ["окна пвх"],
        "long_tail": [],
        "excluded": [{"keyword": "бесплатно", "reason": "нецелевой"}],
    }
    payload["cluster_plan"] = [
        {
            "cluster_id": "cluster-1",
            "page_type": "service",
            "target_url_hint": "/okna",
            "priority": "high",
            "rationale": "спрос",
        }
    ]
    payload["quick_wins"] = ["Добавить цены"]
    recommendation.payload = payload
    read_with_strategy = to_recommendation_read(recommendation)
    assert read_with_strategy.keyword_strategy is not None
    assert read_with_strategy.keyword_strategy.primary == "пластиковые окна"
    assert read_with_strategy.cluster_plan[0].cluster_id == "cluster-1"
    assert read_with_strategy.quick_wins == ["Добавить цены"]


async def test_recommendation_filters_unknown_cluster_plan_ids(
    database: Database,
    settings: Settings,
) -> None:
    from research_panel.services.run import RunService

    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    run_id = await run_research(database, settings, project_id, providers)
    async with database.session() as session:
        analysis = await RunService(session, settings).get_analysis(run_id)
    cluster_id = analysis.clusters[0].id
    payload = llm_payload()
    payload["cluster_plan"] = [
        {
            "cluster_id": cluster_id,
            "page_type": "service",
            "target_url_hint": "/okna",
            "priority": "high",
            "rationale": "Основной спрос.",
        },
        {
            "cluster_id": "missing-cluster",
            "page_type": "article",
            "target_url_hint": "/missing",
            "priority": "low",
            "rationale": "Выдуманный кластер.",
        },
    ]
    llm = FakeLlm(payload=payload)

    async with database.session() as session:
        recommendation = await RecommendationService(session, settings).generate(run_id, llm=llm)

    assert recommendation.status is RecommendationStatus.SUCCESS
    assert [item["cluster_id"] for item in recommendation.payload["cluster_plan"]] == [cluster_id]


async def test_recommendation_filters_unknown_opportunities(
    database: Database,
    settings: Settings,
) -> None:
    from research_panel.repositories.snapshot import SnapshotRepository

    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    run_id = await run_research(database, settings, project_id, providers)
    async with database.session() as session:
        snapshot = await SnapshotRepository(session).get_by_run(run_id)
    assert snapshot is not None
    data = dict(snapshot.data or {})
    stored_analysis = dict(data.get("analysis") or {})
    opportunity = {
        "keyword": "свободный спрос",
        "volume": 700,
        "relevance": 0.8,
        "intent": "commercial",
        "priority": "high",
        "priority_score": 75.0,
        "sources": ["semrush_fullsearch"],
        "reason": "Спрос есть, конкуренты не покрывают.",
    }
    stored_analysis["opportunities"] = [opportunity]
    data["analysis"] = stored_analysis
    async with database.session() as session:
        row = await SnapshotRepository(session).get_by_run(run_id)
        assert row is not None
        row.data = data
        await session.commit()
    payload = llm_payload()
    payload["opportunity_plan"] = [
        {
            "keyword": "свободный спрос",
            "volume": 700,
            "difficulty": 20,
            "action": "new_page",
            "target_cluster_id": None,
            "rationale": "Свободный спрос.",
        },
        {
            "keyword": "выдуманный спрос",
            "volume": 100,
            "difficulty": 10,
            "action": "skip",
            "target_cluster_id": None,
            "rationale": "Нет в данных.",
        },
        {
            "keyword": "свободный спрос",
            "volume": 700,
            "difficulty": 20,
            "action": "extend_page",
            "target_cluster_id": "missing-cluster",
            "rationale": "Несуществующий кластер.",
        },
    ]
    llm = FakeLlm(payload=payload)

    async with database.session() as session:
        recommendation = await RecommendationService(session, settings).generate(run_id, llm=llm)

    assert recommendation.status is RecommendationStatus.SUCCESS
    assert [item["keyword"] for item in recommendation.payload["opportunity_plan"]] == ["свободный спрос"]


async def test_recommendation_invalid_payload_exhausts_attempts(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    run_id = await run_research(database, settings, project_id, providers)
    llm = FakeLlm(payload={"unexpected": "shape"})

    async with database.session() as session:
        recommendation = await RecommendationService(session, settings).generate(run_id, llm=llm)

    assert recommendation.status is RecommendationStatus.ERROR
    assert recommendation.error_code == "invalid_response"
    assert len(llm.prompts) == 4


async def test_spend_block_is_reported_as_source_error(
    database: Database,
    settings: Settings,
) -> None:
    from tests.fakes import FakeSerp

    class BlockedSerp(FakeSerp):
        async def search(self, query: str, *, engine: Any, region: Any, device: Any) -> Any:
            raise SpendLimitExceeded(
                "Лимит расходов SerpAPI исчерпан: 5000 из 5000 кредитов за декабрь 2026."
            )

    project_id = await prepare_project(database, settings)
    async with database.session() as session:
        service = ResearchService(
            session,
            settings,
            provider_factory=FakeFactory(ProviderSet(serpapi=BlockedSerp())),
        )
        summary = await service.start_research(
            project_id,
            ResearchRequest(),
            actor=Actor.UI,
        )
        await service.execute_run(summary.id)
        run = await RunRepository(session).get(summary.id)
        snapshot = await SnapshotRepository(session).get_by_run(summary.id)

    assert run is not None
    assert run.status in (RunStatus.PARTIAL, RunStatus.ERROR)
    assert snapshot is not None
    assert "Лимит расходов SerpAPI" in snapshot.source_statuses["serpapi"]["error"]
