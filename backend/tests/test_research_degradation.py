"""Отказ источников: PARTIAL вместо ERROR, cooldown, деградация снимка."""

from __future__ import annotations

from typing import Any

import pytest

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.core.exceptions import SpendLimitExceeded
from research_panel.models.enums import Actor, ServiceName
from research_panel.providers.base import CheckResult, DemandKeyword, ProviderError, ProviderKind
from research_panel.providers.breaker import ProviderCooldown
from research_panel.providers.cache import MemoryCache
from research_panel.providers.registry import ProviderSet
from research_panel.repositories.run import RunRepository
from research_panel.repositories.snapshot import SnapshotRepository
from research_panel.schemas.research import ResearchRequest
from research_panel.schemas.settings import ServiceCheckRequest
from research_panel.services.research import ResearchService
from research_panel.services.run import RunService
from research_panel.services.settings import SettingsService
from tests.fakes import FakeCheckProvider, FakeFactory, FakeSemrush, ScenarioProviders
from tests.scenario import prepare_project, provider_set


class QuestionsBrokenSemrush(FakeSemrush):
    """SemRush отвечает по related и падает на вопросах."""

    async def phrase_questions(
        self,
        phrase: str,
        *,
        database: str,
        limit: int,
        device: str = "desktop",
    ) -> list[DemandKeyword]:
        raise ProviderError(ProviderKind.QUOTA, "sem questions down", provider="semrush")


async def _run(
    database: Database,
    settings: Settings,
    project_id: int,
    providers: ScenarioProviders,
    cooldown: ProviderCooldown | None = None,
) -> int:
    provider_set_value: ProviderSet = providers.as_provider_set()
    provider_set_value.cooldown = cooldown
    async with database.session() as session:
        service = ResearchService(
            session,
            settings,
            provider_factory=FakeFactory(provider_set_value),
        )
        summary = await service.start_research(project_id, ResearchRequest(), actor=Actor.UI)
        await service.execute_run(summary.id)
        return summary.id


async def _state(database: Database, run_id: int) -> tuple[Any, dict[str, Any], dict[str, Any]]:
    async with database.session() as session:
        run = await RunRepository(session).get(run_id)
        snapshot = await SnapshotRepository(session).get_by_run(run_id)
    assert run is not None
    assert snapshot is not None
    return run, snapshot.source_statuses, snapshot.data


async def test_semrush_auth_keeps_keysso_data_and_marks_degradation(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    providers.semrush.error = ProviderError(ProviderKind.AUTH, "sem down", provider="semrush")

    run_id = await _run(database, settings, project_id, providers)
    run, statuses, data = await _state(database, run_id)

    assert providers.semrush.phrases
    assert providers.semrush.databases
    assert run.status.value == "partial"
    assert "sem down" in (run.error or "")
    assert statuses["semrush"]["status"] == "error"
    assert statuses["semrush"]["error"] == "sem down"
    assert statuses["keysso"]["status"] == "success"
    sources = {row["source"] for row in data["demand"]}
    assert "keysso_similar" in sources
    assert "semrush_fullsearch" not in sources
    assert data["serp"]["organic"]

    assert data["degradation"]["degraded"] is True
    degraded = {item["source"]: item for item in data["degradation"]["sources"]}
    assert set(degraded) == {"semrush"}
    assert degraded["semrush"]["status"] == "error"
    assert {"kd", "traffic", "questions"} <= set(degraded["semrush"]["lost_metrics"])
    assert {
        "intents",
        "serp_features",
        "trends",
        "backlinks",
        "domain_overview",
        "gap",
        "pages",
        "url_keywords",
        "position_changes",
    } <= set(degraded["semrush"]["lost_metrics"])
    assert {"kd", "traffic", "questions"} <= set(data["degradation"]["lost_metrics"])
    assert data["degradation"]["notes"]
    assert data["analysis"]["degradation"]["degraded"] is True

    async with database.session() as session:
        detail = await RunService(session, settings).get_detail(run_id)
    assert detail.degradation.degraded is True
    assert detail.degradation.sources[0].source == "semrush"
    assert detail.source_statuses["semrush"].status == "error"


async def test_semrush_spend_limit_marks_partial_not_error(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    providers.semrush.error = SpendLimitExceeded(
        "Лимит расходов SemRush исчерпан: 100 из 100 кредитов за декабрь 2026."
    )

    run_id = await _run(database, settings, project_id, providers)
    run, statuses, data = await _state(database, run_id)

    assert run.status.value == "partial"
    assert statuses["semrush"]["status"] == "error"
    assert statuses["semrush"]["code"] == "spend_limit"
    assert "Лимит расходов SemRush" in statuses["semrush"]["error"]
    assert statuses["keysso"]["status"] == "success"
    assert data["demand"]
    assert data["degradation"]["sources"][0]["code"] == "spend_limit"


async def test_semrush_and_serpapi_outage_leaves_partial_on_keysso(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    providers.semrush.error = ProviderError(ProviderKind.AUTH, "sem down", provider="semrush")
    providers.serpapi.error = ProviderError(ProviderKind.AUTH, "serp down", provider="serpapi")

    run_id = await _run(database, settings, project_id, providers)
    run, statuses, data = await _state(database, run_id)

    assert run.status.value == "partial"
    assert statuses["semrush"]["status"] == "error"
    assert statuses["serpapi"]["status"] == "error"
    assert statuses["keysso"]["status"] == "success"
    assert {row["source"] for row in data["demand"]} == {"keysso_similar"}
    assert data["degradation"]["degraded"] is True
    assert {item["source"] for item in data["degradation"]["sources"]} == {"semrush", "serpapi"}


async def test_cooldown_skips_source_until_successful_check(
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_id = await prepare_project(database, settings)
    cooldown = ProviderCooldown(MemoryCache())
    providers, _ = provider_set()
    providers.semrush.error = ProviderError(ProviderKind.AUTH, "sem down", provider="semrush")

    first = await _run(database, settings, project_id, providers, cooldown)
    _, first_statuses, _ = await _state(database, first)
    assert providers.semrush.phrases
    assert first_statuses["semrush"]["status"] == "error"
    assert first_statuses["semrush"]["code"] is None

    providers.semrush.error = None
    calls_before = len(providers.semrush.phrases)
    second = await _run(database, settings, project_id, providers, cooldown)
    second_run, second_statuses, _ = await _state(database, second)
    assert len(providers.semrush.phrases) == calls_before
    assert second_run.status.value == "partial"
    assert second_statuses["semrush"]["status"] == "error"
    assert second_statuses["semrush"]["code"] == "cooldown"
    assert "на паузе" in second_statuses["semrush"]["error"]

    monkeypatch.setattr(
        "research_panel.services.settings.build_provider_cooldown",
        lambda _settings: cooldown,
    )
    monkeypatch.setattr(
        "research_panel.services.settings.build_check_provider",
        lambda *args, **kwargs: FakeCheckProvider(result=CheckResult(status="ok", message="ok")),
    )
    async with database.session() as session:
        check = await SettingsService(session, settings).test_service(
            ServiceName.SEMRUSH,
            ServiceCheckRequest(),
            actor=Actor.UI,
        )
    assert check.status == "ok"

    third = await _run(database, settings, project_id, providers, cooldown)
    third_run, third_statuses, _ = await _state(database, third)
    assert len(providers.semrush.phrases) > calls_before
    assert third_run.status.value == "success"
    assert third_statuses["semrush"]["status"] == "success"


async def test_partially_answered_source_makes_run_partial(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    providers.semrush = QuestionsBrokenSemrush(
        related=[DemandKeyword("установка пластиковых окон", 8000, "semrush")],
    )

    run_id = await _run(database, settings, project_id, providers)
    run, statuses, data = await _state(database, run_id)

    assert run.status.value == "partial"
    assert statuses["semrush"]["status"] == "partial"
    assert statuses["semrush"]["error"] == "sem questions down"
    assert statuses["semrush"]["items"] > 0
    assert statuses["serpapi"]["status"] == "success"
    assert data["degradation"]["degraded"] is True


async def test_questions_fall_back_to_keysso_similar(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    providers.semrush = QuestionsBrokenSemrush(
        related=[DemandKeyword("установка пластиковых окон", 8000, "semrush")],
    )
    providers.keysso.similar = [
        DemandKeyword("как выбрать пластиковые окна", 500, "keysso"),
        DemandKeyword("сколько стоит окно пвх", 700, "keysso"),
        DemandKeyword("окна пвх купить", 8000, "keysso"),
    ]

    run_id = await _run(database, settings, project_id, providers)
    _, _, data = await _state(database, run_id)

    related = data["related"]
    assert related["questions_source"] == "keysso"
    assert {"как выбрать пластиковые окна", "сколько стоит окно пвх"} <= set(related["questions"])
    assert "окна пвх купить" not in related["questions"]
    assert "вопросы: 2 из похожих запросов Keys.so" in data["pipeline"][0]["notes"]
