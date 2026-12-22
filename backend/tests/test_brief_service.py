"""BriefService: selection, prompt, repair and error codes."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.core.exceptions import Conflict, NotFound, ValidationFailed
from research_panel.models.audit_log import AuditLog
from research_panel.models.enums import Actor, ContentBriefStatus, RunStatus
from research_panel.providers.base import ProviderError, ProviderKind
from research_panel.repositories.content_brief import ContentBriefRepository
from research_panel.repositories.query import QueryRepository
from research_panel.repositories.run import RunRepository
from research_panel.schemas.brief import ContentBriefCreate
from research_panel.services.brief import BriefService
from research_panel.services.run import RunService
from tests.brief_data import brief_payload
from tests.fakes import FakeLlm, RecordingDispatcher
from tests.monitoring_data import insert_run, insert_snapshot, snapshot_data
from tests.scenario import prepare_project, provider_set, run_research


async def _prepared_run(database: Database, settings: Settings) -> tuple[int, str]:
    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    run_id = await run_research(database, settings, project_id, providers)
    async with database.session() as session:
        analysis = await RunService(session, settings).get_analysis(run_id)
    return run_id, analysis.clusters[0].id


async def test_start_creates_pending_brief_and_dispatches(
    database: Database,
    settings: Settings,
) -> None:
    run_id, cluster_id = await _prepared_run(database, settings)
    dispatcher = RecordingDispatcher()

    async with database.session() as session:
        brief = await BriefService(session, settings, dispatcher=dispatcher).start(
            run_id,
            ContentBriefCreate(cluster_id=cluster_id),
            actor=Actor.UI,
        )
        audit = (await session.execute(select(AuditLog))).scalars().all()

    assert brief.status == "pending"
    assert brief.cluster_id == cluster_id
    assert brief.target_keyword
    assert dispatcher.briefs == [brief.id]
    assert audit[-1].action == "brief.create"


async def test_unknown_cluster_is_not_found(database: Database, settings: Settings) -> None:
    run_id, _ = await _prepared_run(database, settings)

    async with database.session() as session:
        with pytest.raises(NotFound):
            await BriefService(session, settings).start(
                run_id,
                ContentBriefCreate(cluster_id="missing-cluster"),
                actor=Actor.UI,
            )


async def test_missing_snapshot_is_conflict(database: Database, settings: Settings) -> None:
    project_id = await prepare_project(database, settings)
    async with database.session() as session:
        query_id = (await QueryRepository(session).list_by_project(project_id))[0].id
        run = await insert_run(
            session,
            project_id=project_id,
            query_id=query_id,
            status=RunStatus.SUCCESS,
            created_at=datetime.now(tz=UTC),
            finished_at=datetime.now(tz=UTC),
        )
        await session.commit()
        run_id = run.id

    async with database.session() as session:
        with pytest.raises(Conflict) as error:
            await BriefService(session, settings).start(
                run_id,
                ContentBriefCreate(),
                actor=Actor.UI,
            )
    assert error.value.code == "snapshot_not_found"


async def test_missing_llm_config_is_validation_error(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await prepare_project(database, settings, with_services=False)
    async with database.session() as session:
        query_id = (await QueryRepository(session).list_by_project(project_id))[0].id
        run = await insert_run(
            session,
            project_id=project_id,
            query_id=query_id,
            status=RunStatus.SUCCESS,
            created_at=datetime.now(tz=UTC),
            finished_at=datetime.now(tz=UTC),
        )
        await insert_snapshot(session, run, snapshot_data())
        await session.commit()
        run_id = run.id

    async with database.session() as session:
        with pytest.raises(ValidationFailed) as error:
            await BriefService(session, settings).start(
                run_id,
                ContentBriefCreate(),
                actor=Actor.UI,
            )
    assert error.value.code == "llm_not_configured"


async def test_generate_success_with_prompt_context(database: Database, settings: Settings) -> None:
    run_id, cluster_id = await _prepared_run(database, settings)
    async with database.session() as session:
        brief = await BriefService(session, settings).start(
            run_id,
            ContentBriefCreate(cluster_id=cluster_id),
            actor=Actor.UI,
        )
    llm = FakeLlm(payload=brief_payload())

    async with database.session() as session:
        generated = await BriefService(session, settings).generate(brief.id, llm=llm)

    assert generated.status == "success"
    assert generated.payload is not None
    assert generated.payload is not None
    assert generated.payload.target_keyword == "пластиковые окна"
    assert "Топ выдачи по целевому ключу:" in llm.prompts[0]
    assert "Окна site1" in llm.prompts[0]
    assert "Описание site1" in llm.prompts[0]
    assert "Конкуренты:" in llm.prompts[0]
    assert "Kd" in llm.prompts[0]
    assert "CPC" in llm.prompts[0]
    assert "site1.ru" in llm.prompts[0]
    assert "Ключи кластера:" not in llm.prompts[0] or "объём" in llm.prompts[0]
    assert "Gaps:" in llm.prompts[0]
    assert "PAA:" in llm.prompts[0] or "Похожие запросы:" in llm.prompts[0]
    assert "Верни только JSON-объект брифа" in llm.prompts[0]
    assert len(llm.prompts[0]) <= 24000


async def test_generate_repairs_invalid_payload(database: Database, settings: Settings) -> None:
    run_id, cluster_id = await _prepared_run(database, settings)
    async with database.session() as session:
        brief = await BriefService(session, settings).start(
            run_id,
            ContentBriefCreate(cluster_id=cluster_id),
            actor=Actor.UI,
        )
    llm = FakeLlm(payloads=[{"bad": "shape"}, brief_payload()])

    async with database.session() as session:
        generated = await BriefService(session, settings).generate(brief.id, llm=llm)

    assert generated.status == "success"
    assert len(llm.prompts) == 2
    assert "Ошибки схемы:" in llm.prompts[1]


async def test_generate_provider_error_has_code(database: Database, settings: Settings) -> None:
    run_id, cluster_id = await _prepared_run(database, settings)
    async with database.session() as session:
        brief = await BriefService(session, settings).start(
            run_id,
            ContentBriefCreate(cluster_id=cluster_id),
            actor=Actor.UI,
        )
    llm = FakeLlm(
        error=ProviderError(
            ProviderKind.TIMEOUT,
            "llm: ReadTimeout: timed out",
            provider="llm",
        )
    )

    async with database.session() as session:
        generated = await BriefService(session, settings).generate(brief.id, llm=llm)

    assert generated.status == "error"
    assert generated.error_code == "timeout"
    assert generated.error == "timeout: llm: ReadTimeout: timed out"
    assert generated.payload is None


async def test_list_and_get_briefs(database: Database, settings: Settings) -> None:
    run_id, cluster_id = await _prepared_run(database, settings)
    async with database.session() as session:
        first = await BriefService(session, settings).start(
            run_id,
            ContentBriefCreate(cluster_id=cluster_id),
            actor=Actor.UI,
        )
        second = await BriefService(session, settings).start(
            run_id,
            ContentBriefCreate(cluster_id=cluster_id, keyword="пластиковые окна цена"),
            actor=Actor.UI,
        )
        service = BriefService(session, settings)
        listed = await service.list_by_run(run_id)
        fetched = await service.get(second.id)

    assert {item.id for item in listed} == {first.id, second.id}
    assert fetched.target_keyword == "пластиковые окна цена"
    assert fetched.status == "pending"


async def test_generate_unknown_brief_is_not_found(database: Database, settings: Settings) -> None:
    async with database.session() as session:
        with pytest.raises(NotFound):
            await BriefService(session, settings).generate(9999, llm=FakeLlm())


async def test_brief_repository_roundtrip(database: Database, settings: Settings) -> None:
    run_id, cluster_id = await _prepared_run(database, settings)
    async with database.session() as session:
        brief = await BriefService(session, settings).start(
            run_id,
            ContentBriefCreate(cluster_id=cluster_id),
            actor=Actor.UI,
        )
        stored = await ContentBriefRepository(session).get(brief.id)
    assert stored is not None
    assert stored.status is ContentBriefStatus.PENDING
    async with database.session() as session:
        run = await RunRepository(session).get(run_id)
    assert run is not None


async def test_prompt_marks_excluded_keywords(database: Database, settings: Settings) -> None:
    from research_panel.repositories.project import ProjectRepository
    from research_panel.schemas.analysis import AnalysisExcludedKeyword
    from research_panel.services.brief import build_brief_prompt

    run_id, _ = await _prepared_run(database, settings)
    async with database.session() as session:
        analysis = await RunService(session, settings).get_analysis(run_id)
        run = await RunRepository(session).get(run_id)
        assert run is not None
        project = await ProjectRepository(session).get(run.project_id)
    assert project is not None
    analysis = analysis.model_copy(
        update={
            "excluded_keywords": [
                AnalysisExcludedKeyword(
                    keyword="алиса аи",
                    volume=100,
                    relevance=0.0,
                    reason="navigational_brand",
                    detail="Бренд чужого продукта.",
                )
            ]
        }
    )
    cluster = analysis.clusters[0]

    prompt = build_brief_prompt(project, analysis, cluster, cluster.main_keyword, cluster.page_type, {})

    assert "Не таргетировать:" in prompt
    assert "алиса аи" in prompt
    assert "Бренд чужого продукта." in prompt


async def test_generate_filters_unknown_competitor_domains(
    database: Database,
    settings: Settings,
) -> None:
    run_id, cluster_id = await _prepared_run(database, settings)
    async with database.session() as session:
        brief = await BriefService(session, settings).start(
            run_id,
            ContentBriefCreate(cluster_id=cluster_id),
            actor=Actor.UI,
        )
    payload = brief_payload(
        competitor_analysis=[
            {
                "domain": "fake.ru",
                "position": 1,
                "covers": "выдуманное",
                "weaknesses": "—",
                "improvement": "—",
            },
            {
                "domain": "site1.ru",
                "position": 2,
                "covers": "реальное покрытие",
                "weaknesses": "—",
                "improvement": "—",
            },
        ]
    )

    async with database.session() as session:
        generated = await BriefService(session, settings).generate(
            brief.id,
            llm=FakeLlm(payload=payload),
        )

    assert generated.status == "success"
    assert generated.payload is not None
    assert [item.domain for item in generated.payload.competitor_analysis] == ["site1.ru"]


async def test_generate_caps_unknown_keywords_and_warns(
    database: Database,
    settings: Settings,
    caplog: pytest.LogCaptureFixture,
) -> None:
    run_id, cluster_id = await _prepared_run(database, settings)
    async with database.session() as session:
        brief = await BriefService(session, settings).start(
            run_id,
            ContentBriefCreate(cluster_id=cluster_id),
            actor=Actor.UI,
        )
    async with database.session() as session:
        analysis = await RunService(session, settings).get_analysis(run_id)
    cluster = next(item for item in analysis.clusters if item.id == cluster_id)
    known = cluster.main_keyword
    outline = [
        {
            "h2": f"Раздел {index}",
            "h3": [],
            "key_points": [],
            "keywords_to_use": [known if index % 2 == 0 else f"выдуманный ключ {index}"],
            "word_count": 200,
        }
        for index in range(10)
    ]
    payload = brief_payload(outline=outline)

    async with database.session() as session:
        generated = await BriefService(session, settings).generate(
            brief.id,
            llm=FakeLlm(payload=payload),
        )

    assert generated.status == "success"
    assert generated.payload is not None
    unknown = [
        keyword for item in generated.payload.outline for keyword in item.keywords_to_use if keyword != known
    ]
    assert len(unknown) == 2
    assert "capped at 20%" in caplog.text


async def test_prompt_budget_drops_blocks_not_schema(
    database: Database,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import research_panel.services.brief as brief_module
    from research_panel.repositories.project import ProjectRepository
    from research_panel.repositories.snapshot import SnapshotRepository
    from research_panel.services.brief import build_brief_prompt

    run_id, cluster_id = await _prepared_run(database, settings)
    async with database.session() as session:
        analysis = await RunService(session, settings).get_analysis(run_id)
        run = await RunRepository(session).get(run_id)
        assert run is not None
        project = await ProjectRepository(session).get(run.project_id)
    assert project is not None
    cluster = next(item for item in analysis.clusters if item.id == cluster_id)
    async with database.session() as session:
        snapshot = await SnapshotRepository(session).get_by_run(run_id)
    assert snapshot is not None
    monkeypatch.setattr(brief_module, "MAX_PROMPT_CHARS", 2500)

    prompt = build_brief_prompt(
        project,
        analysis,
        cluster,
        cluster.main_keyword,
        cluster.page_type,
        snapshot.data,
    )

    assert len(prompt) <= 2500
    assert "Верни только JSON-объект брифа" in prompt


async def test_prompt_contains_cluster_opportunities(
    database: Database,
    settings: Settings,
) -> None:
    from research_panel.repositories.project import ProjectRepository
    from research_panel.repositories.snapshot import SnapshotRepository
    from research_panel.schemas.analysis import AnalysisOpportunity
    from research_panel.services.brief import build_brief_prompt

    run_id, cluster_id = await _prepared_run(database, settings)
    async with database.session() as session:
        analysis = await RunService(session, settings).get_analysis(run_id)
        run = await RunRepository(session).get(run_id)
        assert run is not None
        project = await ProjectRepository(session).get(run.project_id)
        snapshot = await SnapshotRepository(session).get_by_run(run_id)
    assert project is not None
    assert snapshot is not None
    cluster = next(item for item in analysis.clusters if item.id == cluster_id)
    opportunity = AnalysisOpportunity(
        keyword=f"{cluster.main_keyword} для маркетплейсов",
        volume=500,
        relevance=0.7,
        intent="commercial",
        priority="high",
        priority_score=80.0,
        difficulty=30,
        cpc=1.2,
        competition=0.4,
        sources=["semrush_fullsearch"],
        reason="Спрос есть, конкуренты не покрывают.",
    )
    analysis = analysis.model_copy(update={"opportunities": [opportunity]})

    prompt = build_brief_prompt(
        project,
        analysis,
        cluster,
        cluster.main_keyword,
        cluster.page_type,
        snapshot.data,
    )

    assert "Свободный спрос рядом с кластером" in prompt
    assert opportunity.keyword in prompt
    assert "новые H2 и FAQ" in prompt


def test_block_assembly_prioritizes_core_blocks() -> None:
    from research_panel.services.brief import _assemble_blocks

    blocks = [(0, ["schema"]), (1, ["core"]), (2, ["low"])]
    limit = len("schema\ncore") + 1

    text = _assemble_blocks(blocks, limit)

    assert "schema" in text
    assert "core" in text
    assert "low" not in text


async def test_generate_invalid_payload_exhausts_attempts(
    database: Database,
    settings: Settings,
) -> None:
    run_id, cluster_id = await _prepared_run(database, settings)
    async with database.session() as session:
        brief = await BriefService(session, settings).start(
            run_id,
            ContentBriefCreate(cluster_id=cluster_id),
            actor=Actor.UI,
        )
    llm = FakeLlm(payload={"bad": "shape"})

    async with database.session() as session:
        generated = await BriefService(session, settings).generate(brief.id, llm=llm)

    assert generated.status == "error"
    assert generated.error_code == "invalid_response"
    assert len(llm.prompts) == 4


def test_brief_target_url_is_validated_and_normalized() -> None:
    assert ContentBriefCreate(target_url=" https://example.ru/okna ").target_url == "https://example.ru/okna"
    assert ContentBriefCreate(target_url="  ").target_url is None
    with pytest.raises(ValidationError):
        ContentBriefCreate(target_url="/okna")
    with pytest.raises(ValidationError):
        ContentBriefCreate(target_url="ftp://example.ru/okna")
