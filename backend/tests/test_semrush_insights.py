from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.core.exceptions import UpstreamError, ValidationFailed
from research_panel.models.enums import ServiceName
from research_panel.providers.base import (
    DomainBacklinksData,
    DomainMetricData,
    DomainPageData,
    KeywordGapData,
    KeywordMetricData,
    PositionChangeData,
    ProviderError,
    ProviderKind,
    SerpResultData,
    UrlKeywordData,
)
from research_panel.providers.breaker import ProviderCooldown
from research_panel.providers.cache import MemoryCache
from research_panel.providers.registry import ProviderSet
from research_panel.repositories.semrush import (
    KeywordMetricRepository,
    SemrushInsightRepository,
)
from research_panel.services.semrush_insights import (
    SemRushInsightsService,
    attach_competitor_context,
    keyword_metrics_payload,
)
from tests.conftest import add_service_setting, create_project
from tests.fakes import FakeFactory, FakeSemrush

V4_KEY = "v4-secret-key-1234"


async def _configure(
    database: Database,
    settings: Settings,
    *,
    enabled: bool = True,
    api_version: str = "v4",
    api_key_v4: str | None = V4_KEY,
) -> None:
    async with database.session() as session:
        await add_service_setting(
            session,
            settings,
            ServiceName.SEMRUSH,
            None,
            api_key_v4=api_key_v4,
            api_version=api_version,
            enabled=enabled,
        )


def _service(
    session: AsyncSession,
    settings: Settings,
    fake: FakeSemrush,
    *,
    cooldown: ProviderCooldown | None = None,
) -> SemRushInsightsService:
    providers = ProviderSet(semrush=fake, cooldown=cooldown)
    return SemRushInsightsService(session, settings, provider_factory=FakeFactory(providers))


async def _project(
    auth_client: AsyncClient,
    *,
    name: str = "Мой проект",
    site_url: str | None = "https://own.ru",
    queries: list[str] | None = None,
    main_query: str | None = "пластиковые окна",
) -> int:
    body = await create_project(
        auth_client,
        name=name,
        site_url=site_url,
        queries=queries or ["пластиковые окна", "монтаж окон"],
        main_query=main_query,
    )
    return int(body["id"])


def _month_offset(offset: int) -> str:
    now = datetime.now(tz=UTC)
    year = now.year
    month = now.month + offset
    while month <= 0:
        month += 12
        year -= 1
    while month > 12:
        month -= 12
        year += 1
    return f"{year:04d}-{month:02d}"


async def test_keyword_metrics_fetches_batches_caches_and_refreshes(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _project(auth_client)
    await _configure(database, settings)
    fake = FakeSemrush(
        metrics={
            "пластиковые окна": KeywordMetricData(
                keyword="пластиковые окна",
                search_volume=18100,
                cpc=0.87,
                keyword_difficulty=47,
                competitive_density=0.97,
                intents=["commercial"],
                trends=[1, 2, 3],
                serp_features=["people_also_ask"],
            ),
            "монтаж окон": KeywordMetricData(
                keyword="монтаж окон",
                search_volume=3200,
                cpc=0.54,
                keyword_difficulty=33,
            ),
        }
    )
    async with database.session() as session:
        service = _service(session, settings, fake)
        first = await service.get_keyword_metrics(project_id)
        stored = await KeywordMetricRepository(session).list_by_project(project_id)
        second = await service.get_keyword_metrics(project_id)
        refreshed = await service.get_keyword_metrics(project_id, refresh=True)

    assert first.source == "semrush"
    assert first.requests == 1
    assert first.total == 2
    assert first.fetched_at is not None
    assert [item.keyword for item in first.items] == ["пластиковые окна", "монтаж окон"]
    assert first.items[0].keyword_difficulty == 47
    assert first.items[0].cpc == 0.87
    assert first.items[0].intents == ["commercial"]
    assert first.items[0].trends == [1, 2, 3]
    assert first.items[0].serp_features == ["people_also_ask"]
    assert first.missing == []
    assert {row.month for row in stored} == {_month_offset(0)}
    assert [row.keyword for row in stored] == ["пластиковые окна", "монтаж окон"]
    assert second.source == "stored"
    assert second.requests == 0
    assert [item.keyword for item in second.items] == ["пластиковые окна", "монтаж окон"]
    assert refreshed.source == "semrush"
    assert refreshed.requests == 1
    assert fake.metric_calls == [
        ["пластиковые окна", "монтаж окон"],
        ["пластиковые окна", "монтаж окон"],
    ]


async def test_keyword_metrics_dry_run_estimates_without_provider(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _project(auth_client)
    await _configure(database, settings)
    fake = FakeSemrush()
    async with database.session() as session:
        result = await _service(session, settings, fake).get_keyword_metrics(
            project_id,
            dry_run=True,
        )

    assert result.dry_run is True
    assert result.items == []
    assert result.requests == 1
    assert result.total == 2
    assert result.estimated_units == 20.0
    assert result.fetched_at is None
    assert fake.metric_calls == []


async def test_keyword_metrics_batches_keywords_and_reports_missing(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _project(auth_client)
    await _configure(database, settings)
    fake = FakeSemrush()
    keywords = [f"ключ {index}" for index in range(150)]
    async with database.session() as session:
        result = await _service(session, settings, fake).get_keyword_metrics(
            project_id,
            keywords=keywords,
        )

    assert len(fake.metric_calls) == 2
    assert len(fake.metric_calls[0]) == 100
    assert len(fake.metric_calls[1]) == 50
    assert result.requests == 2
    assert len(result.missing) == 150
    assert result.items == []


async def test_keyword_metrics_normalizes_dedupes_and_validates_query_ids(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _project(auth_client)
    await _configure(database, settings)
    fake = FakeSemrush(
        metrics={
            "Окна": KeywordMetricData(keyword="Окна", keyword_difficulty=20),
        }
    )
    async with database.session() as session:
        service = _service(session, settings, fake)
        result = await service.get_keyword_metrics(
            project_id,
            keywords=["  Окна ", "окна", "окна"],
        )
        assert len(fake.metric_calls[0]) == 1
        assert fake.metric_calls[0][0] == "Окна"
        assert [item.keyword for item in result.items] == ["Окна"]
        with pytest.raises(ValidationFailed) as unknown:
            await service.get_keyword_metrics(project_id, query_ids=[999999])
        with pytest.raises(ValidationFailed):
            await service.get_keyword_metrics(project_id, keywords=["   "])

    assert unknown.value.code == "validation_failed"


async def test_module_disabled_raises_without_provider_calls(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _project(auth_client)
    await _configure(database, settings, enabled=False)
    fake = FakeSemrush()
    async with database.session() as session:
        service = _service(session, settings, fake)
        for call in (
            lambda: service.get_keyword_metrics(project_id),
            lambda: service.get_domain_overview(project_id, domain="competitor.ru"),
            lambda: service.get_domain_backlinks(project_id, domain="competitor.ru"),
            lambda: service.get_serp_features(project_id),
            lambda: service.get_keyword_gap(project_id, competitor="competitor.ru"),
            lambda: service.get_domain_pages(project_id),
            lambda: service.get_url_keywords(project_id, url="https://own.ru/okna"),
            lambda: service.get_position_changes(project_id),
        ):
            with pytest.raises(ValidationFailed) as error:
                await call()
            assert error.value.code == "module_not_available"
            assert error.value.details == {"module": "semrush"}

    assert fake.metric_calls == []
    assert fake.summary_calls == []
    assert fake.backlinks_calls == []
    assert fake.serp_calls == []
    assert fake.gap_calls == []
    assert fake.page_calls == []
    assert fake.url_keyword_calls == []
    assert fake.change_calls == []


async def test_v3_version_is_unavailable_for_insights(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _project(auth_client)
    await _configure(database, settings, api_version="v3")
    fake = FakeSemrush()
    async with database.session() as session:
        with pytest.raises(ValidationFailed) as error:
            await _service(session, settings, fake).get_domain_backlinks(
                project_id,
                domain="competitor.ru",
            )

    assert error.value.code == "module_not_available"
    assert fake.backlinks_calls == []


async def test_cooldown_raises_provider_error_without_provider_call(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _project(auth_client)
    await _configure(database, settings)
    cooldown = ProviderCooldown(MemoryCache())
    await cooldown.trip("semrush", "auth_failed", "Неверный ключ", ttl=600)
    fake = FakeSemrush()
    async with database.session() as session:
        with pytest.raises(UpstreamError) as error:
            await _service(session, settings, fake, cooldown=cooldown).get_keyword_metrics(project_id)

    assert error.value.http_status == 502
    assert error.value.details == {"provider": "semrush", "code": "cooldown"}
    assert fake.metric_calls == []


async def test_provider_error_maps_to_upstream_error(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _project(auth_client)
    await _configure(database, settings)
    fake = FakeSemrush(
        insights_error=ProviderError(ProviderKind.UNAVAILABLE, "semrush down", provider="semrush"),
        backlinks_data=DomainBacklinksData(score=10),
    )
    async with database.session() as session:
        with pytest.raises(UpstreamError) as error:
            await _service(session, settings, fake).get_domain_backlinks(
                project_id,
                domain="competitor.ru",
            )

    assert error.value.details == {"provider": "semrush", "code": "unavailable"}
    assert "semrush down" in error.value.message
    assert fake.backlinks_calls == ["competitor.ru"]


async def test_domain_overview_fetches_summary_and_trend_and_caches(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _project(auth_client)
    await _configure(database, settings)
    current = _month_offset(0)
    previous_two = _month_offset(-2)
    previous_one = _month_offset(-1)
    fake = FakeSemrush(
        summary_data=DomainMetricData(
            month=current,
            rank=12,
            organic_positions=4500,
            organic_traffic=120000,
            positions_top3=120,
            positions_top4_10=450,
            positions_top11_20=600,
            new_keywords=80,
            lost_keywords=30,
            branded_traffic=15000,
        ),
        trend_rows=[
            DomainMetricData(month=previous_two, rank=15, organic_traffic=100000),
            DomainMetricData(month=previous_one, rank=14, organic_traffic=110000),
        ],
    )
    async with database.session() as session:
        service = _service(session, settings, fake)
        first = await service.get_domain_overview(project_id, domain="competitor.ru", months=3)
        second = await service.get_domain_overview(project_id, domain="competitor.ru", months=3)
        refreshed = await service.get_domain_overview(
            project_id,
            domain="competitor.ru",
            months=3,
            refresh=True,
        )

    assert first.domain == "competitor.ru"
    assert first.source == "semrush"
    assert first.latest is not None
    assert first.latest.month == current
    assert first.latest.rank == 12
    assert first.latest.organic_traffic == 120000
    assert [item.month for item in first.history] == [previous_two, previous_one, current]
    assert first.warnings == []
    assert second.source == "stored"
    assert refreshed.source == "semrush"
    assert len(fake.summary_calls) == 2
    assert len(fake.trend_calls) == 2
    assert fake.summary_calls[0] == ("competitor.ru", current)
    assert fake.trend_calls[0] == ("competitor.ru", previous_two, previous_one)


async def test_domain_overview_defaults_to_site_domain_and_validates(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _project(auth_client, site_url="https://own.ru/page")
    await _configure(database, settings)
    fake = FakeSemrush(
        summary_data=DomainMetricData(month=_month_offset(0), rank=3),
    )
    async with database.session() as session:
        service = _service(session, settings, fake)
        result = await service.get_domain_overview(project_id, months=1)
        assert result.domain == "own.ru"
        assert fake.summary_calls[0][0] == "own.ru"
        with pytest.raises(ValidationFailed):
            await service.get_domain_overview(project_id, months=25)
        with pytest.raises(ValidationFailed):
            await service.get_domain_overview(project_id, months=0)

    no_site_id = await _project(auth_client, name="Проект без сайта", site_url=None)
    fake2 = FakeSemrush()
    async with database.session() as session:
        with pytest.raises(ValidationFailed) as error:
            await _service(session, settings, fake2).get_domain_overview(no_site_id)

    assert error.value.code == "validation_failed"
    assert fake2.summary_calls == []


class _TrendBrokenSemrush(FakeSemrush):
    async def domain_trend(
        self,
        domain: str,
        *,
        database: str,
        date_from: str,
        date_to: str,
        device: str = "desktop",
    ) -> list[DomainMetricData]:
        raise ProviderError(ProviderKind.UNAVAILABLE, "trend down", provider="semrush")


async def test_domain_overview_partial_warns_and_keeps_summary(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _project(auth_client)
    await _configure(database, settings)
    fake = _TrendBrokenSemrush(
        summary_data=DomainMetricData(month=_month_offset(0), rank=12),
    )
    async with database.session() as session:
        result = await _service(session, settings, fake).get_domain_overview(
            project_id,
            domain="competitor.ru",
            months=2,
        )

    assert result.latest is not None
    assert result.latest.rank == 12
    assert result.warnings
    assert "История домена недоступна" in result.warnings[0]


async def test_domain_overview_full_failure_raises(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _project(auth_client)
    await _configure(database, settings)
    fake = FakeSemrush(
        insights_error=ProviderError(ProviderKind.UNAVAILABLE, "all down", provider="semrush"),
    )
    async with database.session() as session:
        with pytest.raises(UpstreamError) as error:
            await _service(session, settings, fake).get_domain_overview(
                project_id,
                domain="competitor.ru",
                months=2,
            )

    assert error.value.details == {"provider": "semrush", "code": "unavailable"}


async def test_domain_backlinks_fetches_and_caches(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _project(auth_client)
    await _configure(database, settings)
    fake = FakeSemrush(
        backlinks_data=DomainBacklinksData(
            score=42.5,
            backlinks_count=1200,
            domains_count=150,
            follows=900,
            nofollows=300,
            new_backlinks=45,
            lost_backlinks=10,
        )
    )
    async with database.session() as session:
        service = _service(session, settings, fake)
        first = await service.get_domain_backlinks(project_id, domain="competitor.ru")
        second = await service.get_domain_backlinks(project_id, domain="competitor.ru")
        refreshed = await service.get_domain_backlinks(
            project_id,
            domain="competitor.ru",
            refresh=True,
        )

    assert first.domain == "competitor.ru"
    assert first.score == 42.5
    assert first.backlinks_count == 1200
    assert first.domains_count == 150
    assert first.follows == 900
    assert first.nofollows == 300
    assert first.new_backlinks == 45
    assert first.lost_backlinks == 10
    assert first.source == "semrush"
    assert first.fetched_at is not None
    assert second.source == "stored"
    assert refreshed.source == "semrush"
    assert fake.backlinks_calls == ["competitor.ru", "competitor.ru"]


async def test_domain_backlinks_invalid_domain_is_rejected(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _project(auth_client)
    await _configure(database, settings)
    fake = FakeSemrush()
    async with database.session() as session:
        with pytest.raises(ValidationFailed):
            await _service(session, settings, fake).get_domain_backlinks(
                project_id,
                domain="not a domain",
            )
    assert fake.backlinks_calls == []


async def test_serp_features_default_keyword_stores_insight_and_reuses_cache(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _project(auth_client)
    await _configure(database, settings)
    fake = FakeSemrush(
        serp_rows=[
            SerpResultData(
                position=1,
                domain="competitor.ru",
                url="https://competitor.ru/okna",
                traffic=2500,
                keyword_serp_features=["people_also_ask"],
            ),
            SerpResultData(
                position=2,
                domain="own.ru",
                url="https://own.ru/okna",
                traffic=1800,
                keyword_serp_features=["ai_overview"],
                serp_feature="ai_overview",
            ),
        ]
    )
    async with database.session() as session:
        service = _service(session, settings, fake)
        first = await service.get_serp_features(project_id)
        stored = await SemrushInsightRepository(session).list_by_kind(project_id, "serp_results")
        limited = await service.get_serp_features(project_id, limit=1)
        refreshed = await service.get_serp_features(project_id, refresh=True)

    assert first.keyword == "пластиковые окна"
    assert first.source == "semrush"
    assert first.paa_present is True
    assert first.ai_overview_present is True
    assert [item.position for item in first.results] == [1, 2]
    assert first.results[0].keyword_serp_features == ["people_also_ask"]
    assert first.results[1].serp_feature == "ai_overview"
    assert len(stored) == 1
    assert stored[0].subject == "пластиковые окна"
    assert stored[0].payload["month"] == _month_offset(0)
    assert limited.source == "stored"
    assert [item.position for item in limited.results] == [1]
    assert refreshed.source == "semrush"
    assert fake.serp_calls == [("пластиковые окна", 10), ("пластиковые окна", 10)]


async def test_serp_features_validates_limit_and_empty_flags(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _project(auth_client)
    await _configure(database, settings)
    fake = FakeSemrush(serp_rows=[])
    async with database.session() as session:
        service = _service(session, settings, fake)
        result = await service.get_serp_features(project_id, keyword="монтаж окон", limit=5)
        with pytest.raises(ValidationFailed):
            await service.get_serp_features(project_id, limit=0)
        with pytest.raises(ValidationFailed):
            await service.get_serp_features(project_id, limit=101)

    assert result.keyword == "монтаж окон"
    assert result.results == []
    assert result.paa_present is False
    assert result.ai_overview_present is False
    assert fake.serp_calls == [("монтаж окон", 5)]


async def test_attach_competitor_context_adds_saved_backlinks_and_overview(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _project(auth_client)
    await _configure(database, settings)
    fake = FakeSemrush(
        summary_data=DomainMetricData(
            month=_month_offset(0),
            rank=12,
            organic_traffic=120000,
        ),
        backlinks_data=DomainBacklinksData(
            score=42.5,
            backlinks_count=1200,
            domains_count=150,
        ),
    )
    async with database.session() as session:
        service = _service(session, settings, fake)
        await service.get_domain_overview(project_id, domain="competitor.ru", months=1)
        await service.get_domain_backlinks(project_id, domain="competitor.ru")
        entries = await attach_competitor_context(
            session,
            project_id,
            [{"domain": "competitor.ru"}, {"domain": "other.ru"}],
        )

    assert entries[0]["backlinks_score"] == 42.5
    assert entries[0]["backlinks_count"] == 1200
    assert entries[0]["backlinks_domains"] == 150
    assert entries[0]["domain_rank"] == 12
    assert entries[0]["organic_traffic"] == 120000
    assert "backlinks_score" not in entries[1]


async def test_keyword_metrics_payload_keeps_latest_month(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _project(auth_client)
    await _configure(database, settings)
    fake = FakeSemrush(
        metrics={
            "пластиковые окна": KeywordMetricData(
                keyword="пластиковые окна",
                keyword_difficulty=47,
            )
        }
    )
    async with database.session() as session:
        service = _service(session, settings, fake)
        await service.get_keyword_metrics(project_id)
        rows = await KeywordMetricRepository(session).list_by_project(project_id)
        payload = keyword_metrics_payload(rows)

    metric = payload["пластиковые окна"]
    assert metric["keyword_difficulty"] == 47
    assert metric["intents"] == []


async def test_brief_prompt_uses_saved_metrics_and_backlinks_context(
    database: Database,
    settings: Settings,
) -> None:
    from research_panel.models.enums import Actor
    from research_panel.models.semrush import (
        DomainBacklink,
        DomainMetricMonthly,
        KeywordMetric,
        SemrushInsight,
    )
    from research_panel.repositories.content_brief import ContentBriefRepository
    from research_panel.repositories.semrush import (
        DomainBacklinkRepository,
        DomainMetricRepository,
        SemrushInsightRepository,
    )
    from research_panel.schemas.brief import ContentBriefCreate
    from research_panel.services.analysis import keyword_norm
    from research_panel.services.brief import BriefService
    from research_panel.services.run import RunService
    from tests.scenario import prepare_project, provider_set, run_research

    project_id = await prepare_project(
        database,
        settings,
        project_kwargs={"site_url": "https://own.ru"},
    )
    providers, _ = provider_set()
    run_id = await run_research(database, settings, project_id, providers)
    async with database.session() as session:
        analysis = await RunService(session, settings).get_analysis(run_id)
    cluster = analysis.clusters[0]
    month = _month_offset(0)
    now = datetime.now(tz=UTC)
    async with database.session() as session:
        await KeywordMetricRepository(session).upsert(
            KeywordMetric(
                project_id=project_id,
                keyword=cluster.main_keyword,
                keyword_norm=keyword_norm(cluster.main_keyword),
                month=month,
                keyword_difficulty=47,
                cpc=0.9,
                intents=["commercial"],
                trends=[10, 20, 30],
                serp_features=["people_also_ask"],
                source="semrush",
                fetched_at=now,
            )
        )
        await DomainBacklinkRepository(session).upsert(
            DomainBacklink(
                project_id=project_id,
                domain="site1.ru",
                score=42.5,
                backlinks_count=1200,
                domains_count=150,
                fetched_at=now,
            )
        )
        await DomainMetricRepository(session).upsert(
            DomainMetricMonthly(
                project_id=project_id,
                domain="site1.ru",
                month=month,
                rank=12,
                organic_traffic=120000,
                fetched_at=now,
            )
        )
        await SemrushInsightRepository(session).upsert(
            SemrushInsight(
                project_id=project_id,
                kind="serp_results",
                subject="пластиковые окна",
                payload={
                    "keyword": "пластиковые окна",
                    "month": month,
                    "limit": 10,
                    "results": [
                        {
                            "position": 1,
                            "domain": "site1.ru",
                            "url": "https://site1.ru/okna",
                            "traffic": 1500,
                            "keyword_serp_features": ["people_also_ask", "ai_overview"],
                            "serp_feature": None,
                        }
                    ],
                    "paa_present": True,
                    "ai_overview_present": True,
                },
                fetched_at=now,
            )
        )
        await session.commit()

    async with database.session() as session:
        updated = await RunService(session, settings).get_analysis(run_id)
    metric_keyword = next(item for item in updated.keywords if item.keyword == cluster.main_keyword)
    assert metric_keyword.difficulty == 47
    assert metric_keyword.intents == ["commercial"]
    assert metric_keyword.trends == [10, 20, 30]
    assert metric_keyword.serp_features == ["people_also_ask"]
    assert "people_also_ask" in updated.serp_patterns.serp_features
    assert "ai_overview" in updated.serp_patterns.serp_features
    assert updated.serp_patterns.paa_present is True
    assert updated.serp_patterns.ai_overview_present is True

    async with database.session() as session:
        brief = await BriefService(session, settings).start(
            run_id,
            ContentBriefCreate(cluster_id=cluster.id),
            actor=Actor.UI,
        )
        stored = await ContentBriefRepository(session).get(brief.id)
    assert stored is not None
    prompt = stored.prompt
    assert cluster.main_keyword in prompt
    assert "Kd 47" in prompt
    assert "интенты commercial" in prompt
    assert "тренды 10→20→30" in prompt
    assert "SERP people_also_ask" in prompt
    assert "авторитет 42.5/100" in prompt
    assert "доменов-доноров 150" in prompt
    assert "рейтинг домена 12" in prompt
    assert "органический трафик 120000" in prompt
    assert "SERP-фичи:" in prompt
    assert "PAA в выдаче: есть" in prompt
    assert "AI Overview в выдаче: есть" in prompt


async def test_recommendation_prompt_uses_saved_competitor_context(
    database: Database,
    settings: Settings,
) -> None:
    from research_panel.models.enums import RecommendationStatus
    from research_panel.models.semrush import DomainBacklink, DomainMetricMonthly, SemrushInsight
    from research_panel.repositories.semrush import (
        DomainBacklinkRepository,
        DomainMetricRepository,
        SemrushInsightRepository,
    )
    from research_panel.services.recommendation import RecommendationService
    from tests.fakes import FakeLlm
    from tests.scenario import llm_payload, prepare_project, provider_set, run_research

    project_id = await prepare_project(
        database,
        settings,
        project_kwargs={"site_url": "https://own.ru"},
    )
    providers, _ = provider_set()
    run_id = await run_research(database, settings, project_id, providers)
    now = datetime.now(tz=UTC)
    async with database.session() as session:
        await DomainBacklinkRepository(session).upsert(
            DomainBacklink(
                project_id=project_id,
                domain="site1.ru",
                score=42.5,
                backlinks_count=1200,
                domains_count=150,
                fetched_at=now,
            )
        )
        await DomainMetricRepository(session).upsert(
            DomainMetricMonthly(
                project_id=project_id,
                domain="site1.ru",
                month=_month_offset(0),
                rank=12,
                organic_traffic=120000,
                organic_positions=4500,
                fetched_at=now,
            )
        )
        await SemrushInsightRepository(session).upsert(
            SemrushInsight(
                project_id=project_id,
                kind="changes_keywords",
                subject="own.ru",
                payload={
                    "kind": "keywords",
                    "domain": "own.ru",
                    "month": _month_offset(0),
                    "limit": 100,
                    "offset": 0,
                    "items": [
                        {
                            "keyword": "пластиковые окна",
                            "url": "https://own.ru/okna",
                            "position": 12,
                            "position_previous": 18,
                            "change": "rise",
                        }
                    ],
                },
                fetched_at=now,
            )
        )
        await session.commit()

    llm = FakeLlm(payload=llm_payload())
    async with database.session() as session:
        recommendation = await RecommendationService(session, settings).generate(run_id, llm=llm)

    assert recommendation.status is RecommendationStatus.SUCCESS
    prompt = llm.prompts[0]
    assert "авторитет 42.5/100" in prompt
    assert "доменов-доноров 150" in prompt
    assert "рейтинг домена 12" in prompt
    assert "органический трафик домена 120000" in prompt
    assert "органических позиций 4500" in prompt
    assert "Быстрые победы 8–20:" in prompt
    assert "пластиковые окна" in prompt


async def test_research_snapshot_gets_saved_competitor_context(
    database: Database,
    settings: Settings,
) -> None:
    from research_panel.models.semrush import DomainBacklink, DomainMetricMonthly
    from research_panel.repositories.semrush import DomainBacklinkRepository, DomainMetricRepository
    from research_panel.repositories.snapshot import SnapshotRepository
    from tests.scenario import prepare_project, provider_set, run_research

    project_id = await prepare_project(
        database,
        settings,
        project_kwargs={"site_url": "https://own.ru"},
    )
    now = datetime.now(tz=UTC)
    async with database.session() as session:
        await DomainBacklinkRepository(session).upsert(
            DomainBacklink(
                project_id=project_id,
                domain="site1.ru",
                score=42.5,
                backlinks_count=1200,
                domains_count=150,
                fetched_at=now,
            )
        )
        await DomainMetricRepository(session).upsert(
            DomainMetricMonthly(
                project_id=project_id,
                domain="site1.ru",
                month=_month_offset(0),
                rank=12,
                organic_traffic=120000,
                fetched_at=now,
            )
        )
        await session.commit()

    providers, _ = provider_set()
    run_id = await run_research(database, settings, project_id, providers)
    async with database.session() as session:
        snapshot = await SnapshotRepository(session).get_by_run(run_id)
    assert snapshot is not None
    entries = {entry["domain"]: entry for entry in snapshot.data["competitors"]}
    site = entries["site1.ru"]
    assert site["backlinks_score"] == 42.5
    assert site["backlinks_count"] == 1200
    assert site["backlinks_domains"] == 150
    assert site["domain_rank"] == 12
    assert site["organic_traffic"] == 120000


async def test_analysis_merges_stored_serp_insight(
    database: Database,
    settings: Settings,
) -> None:
    from research_panel.models.semrush import SemrushInsight
    from research_panel.repositories.semrush import SemrushInsightRepository
    from research_panel.services.run import RunService
    from tests.scenario import prepare_project, provider_set, run_research

    project_id = await prepare_project(database, settings)
    providers, _ = provider_set()
    run_id = await run_research(database, settings, project_id, providers)
    async with database.session() as session:
        await SemrushInsightRepository(session).upsert(
            SemrushInsight(
                project_id=project_id,
                kind="serp_results",
                subject="пластиковые окна",
                payload={
                    "keyword": "пластиковые окна",
                    "month": _month_offset(0),
                    "limit": 10,
                    "results": [
                        {
                            "position": 1,
                            "domain": "site1.ru",
                            "url": "https://site1.ru/okna",
                            "traffic": 1500,
                            "keyword_serp_features": ["people_also_ask"],
                            "serp_feature": "sitelinks",
                        }
                    ],
                    "paa_present": True,
                    "ai_overview_present": False,
                },
                fetched_at=datetime.now(tz=UTC),
            )
        )
        await session.commit()

    async with database.session() as session:
        analysis = await RunService(session, settings).get_analysis(run_id)

    assert "people_also_ask" in analysis.serp_patterns.serp_features
    assert "sitelinks" in analysis.serp_patterns.serp_features
    assert analysis.serp_patterns.paa_present is True
    assert analysis.serp_patterns.ai_overview_present is False


async def test_keyword_gap_defaults_filters_caches_and_dry_run(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _project(auth_client)
    await _configure(database, settings)
    fake = FakeSemrush(
        gap_rows=[
            KeywordGapData(
                keyword="монтаж пластиковых окон",
                gap_type="missing",
                competitor_position=3,
                own_position=None,
                competitor_url="https://competitor.ru/okna",
                volume=3200,
                keyword_difficulty=47,
                intents=["commercial", "informational"],
            ),
            KeywordGapData(
                keyword="пластиковые окна цена",
                gap_type="strong",
                competitor_position=2,
                own_position=8,
                volume=5400,
            ),
        ]
    )
    async with database.session() as session:
        service = _service(session, settings, fake)
        dry = await service.get_keyword_gap(
            project_id,
            competitor="competitor.ru",
            dry_run=True,
        )
        first = await service.get_keyword_gap(project_id, competitor="competitor.ru")
        stored = await SemrushInsightRepository(session).list_by_kind(project_id, "gap")
        stored_subject = stored[0].subject
        stored_payload = dict(stored[0].payload)
        second = await service.get_keyword_gap(project_id, competitor="competitor.ru")
        refreshed = await service.get_keyword_gap(
            project_id,
            competitor="competitor.ru",
            refresh=True,
        )
        strong = await service.get_keyword_gap(
            project_id,
            competitor="competitor.ru",
            gap_type="strong",
        )

    assert dry.dry_run is True
    assert dry.estimated_units == 1000.0
    assert dry.total == 50
    assert dry.items == []
    assert fake.gap_calls[0] == ("competitor.ru", "own.ru", "missing", 50, 0)
    assert first.competitor == "competitor.ru"
    assert first.own_domain == "own.ru"
    assert first.gap_type == "missing"
    assert first.source == "semrush"
    assert first.fetched_at is not None
    assert [item.keyword for item in first.items] == ["монтаж пластиковых окон"]
    assert first.items[0].gap_type == "missing"
    assert first.items[0].competitor_position == 3
    assert first.items[0].intents == ["commercial", "informational"]
    assert first.items[0].competitor_url == "https://competitor.ru/okna"
    assert first.items[0].keyword_difficulty == 47
    assert stored_subject == "competitor.ru"
    assert stored_payload["own_domain"] == "own.ru"
    assert stored_payload["gap_type"] == "missing"
    assert second.source == "stored"
    assert [item.keyword for item in second.items] == ["монтаж пластиковых окон"]
    assert refreshed.source == "semrush"
    assert strong.source == "semrush"
    assert strong.gap_type == "strong"
    assert [item.gap_type for item in strong.items] == ["strong"]
    assert [call[2] for call in fake.gap_calls] == ["missing", "missing", "strong"]


async def test_keyword_gap_requires_site_url_and_validates(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    await _configure(database, settings)
    no_site_id = await _project(auth_client, name="Без сайта", site_url=None)
    project_id = await _project(auth_client, name="С сайтом")
    fake = FakeSemrush(gap_rows=[])
    async with database.session() as session:
        service = _service(session, settings, fake)
        with pytest.raises(ValidationFailed) as no_site:
            await service.get_keyword_gap(no_site_id, competitor="competitor.ru")
        with pytest.raises(ValidationFailed):
            await service.get_keyword_gap(project_id, competitor="competitor.ru", gap_type="bad")
        with pytest.raises(ValidationFailed):
            await service.get_keyword_gap(project_id, competitor="competitor.ru", limit=0)
        with pytest.raises(ValidationFailed):
            await service.get_keyword_gap(project_id, competitor="competitor.ru", limit=501)
        with pytest.raises(ValidationFailed):
            await service.get_keyword_gap(project_id, competitor="competitor.ru", offset=-1)
        with pytest.raises(ValidationFailed):
            await service.get_keyword_gap(project_id, competitor=" ")
        with pytest.raises(ValidationFailed):
            await service.get_keyword_gap(project_id, competitor="competitor.ru", month="2026-13")

    assert no_site.value.code == "validation_failed"
    assert fake.gap_calls == []


async def test_domain_pages_defaults_caches_and_validates(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _project(auth_client)
    await _configure(database, settings)
    fake = FakeSemrush(
        page_rows=[
            DomainPageData(
                url="https://own.ru/okna",
                organic_positions=120,
                organic_traffic=2500,
                traffic_percent=12.5,
                intent_breakdown={"commercial": 4, "informational": 1},
            )
        ]
    )
    async with database.session() as session:
        service = _service(session, settings, fake)
        first = await service.get_domain_pages(project_id)
        stored = await SemrushInsightRepository(session).list_by_kind(project_id, "pages")
        second = await service.get_domain_pages(project_id)
        refreshed = await service.get_domain_pages(project_id, refresh=True)
        page = await service.get_domain_pages(project_id, limit=10, offset=0)
        with pytest.raises(ValidationFailed):
            await service.get_domain_pages(project_id, limit=0)
        with pytest.raises(ValidationFailed):
            await service.get_domain_pages(project_id, limit=501)
        with pytest.raises(ValidationFailed):
            await service.get_domain_pages(project_id, offset=-1)

    assert first.domain == "own.ru"
    assert first.source == "semrush"
    assert first.items[0].url == "https://own.ru/okna"
    assert first.items[0].organic_positions == 120
    assert first.items[0].organic_traffic == 2500
    assert first.items[0].traffic_percent == 12.5
    assert first.items[0].intent_breakdown == {"commercial": 4, "informational": 1}
    assert stored[0].subject == "own.ru"
    assert stored[0].payload["domain"] == "own.ru"
    assert second.source == "stored"
    assert page.source == "stored"
    assert refreshed.source == "semrush"
    assert fake.page_calls == [("own.ru", 100, 0), ("own.ru", 100, 0)]


async def test_url_keywords_normalizes_validates_and_caches(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _project(auth_client)
    await _configure(database, settings)
    fake = FakeSemrush(
        url_keyword_rows=[
            UrlKeywordData(
                keyword="пластиковые окна",
                position=3,
                position_previous=5,
                volume=12000,
                keyword_difficulty=47,
                intents=["commercial"],
                traffic=450,
                url="https://own.ru/okna",
            )
        ]
    )
    async with database.session() as session:
        service = _service(session, settings, fake)
        first = await service.get_url_keywords(
            project_id,
            url=" https://www.own.ru/okna/ ",
        )
        stored = await SemrushInsightRepository(session).list_by_kind(project_id, "url_keywords")
        second = await service.get_url_keywords(
            project_id,
            url="https://own.ru/okna",
        )
        refreshed = await service.get_url_keywords(
            project_id,
            url="https://own.ru/okna",
            refresh=True,
        )
        with pytest.raises(ValidationFailed) as invalid:
            await service.get_url_keywords(project_id, url="not-a-url")
        with pytest.raises(ValidationFailed):
            await service.get_url_keywords(project_id, url="")

    assert first.url == "https://own.ru/okna"
    assert first.source == "semrush"
    assert first.items[0].keyword == "пластиковые окна"
    assert first.items[0].position_previous == 5
    assert first.items[0].traffic == 450
    assert stored[0].subject == "https://own.ru/okna"
    assert stored[0].payload["url"] == "https://own.ru/okna"
    assert second.source == "stored"
    assert refreshed.source == "semrush"
    assert fake.url_keyword_calls == [
        ("https://own.ru/okna", 100, 0),
        ("https://own.ru/okna", 100, 0),
    ]
    assert invalid.value.code == "validation_failed"


async def test_position_changes_filters_summary_and_cache(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _project(auth_client)
    await _configure(database, settings)
    fake = FakeSemrush(
        change_rows=[
            PositionChangeData(
                change="rise",
                keyword="монтаж пластиковых окон",
                url="https://own.ru/montazh",
                position=12,
                position_previous=18,
            ),
            PositionChangeData(
                change="new",
                keyword="окна пвх",
                url="https://own.ru/okna",
                position=9,
            ),
            PositionChangeData(
                change="lost",
                keyword="старые окна",
                position_previous=15,
            ),
            PositionChangeData(
                change="fall",
                keyword="окна цена",
                position=25,
                position_previous=19,
            ),
        ]
    )
    async with database.session() as session:
        service = _service(session, settings, fake)
        all_changes = await service.get_position_changes(project_id)
        stored = await SemrushInsightRepository(session).list_by_kind(project_id, "changes_keywords")
        rises = await service.get_position_changes(project_id, change="rise")
        pages = await service.get_position_changes(project_id, kind="pages")
        with pytest.raises(ValidationFailed):
            await service.get_position_changes(project_id, kind="weird")
        with pytest.raises(ValidationFailed):
            await service.get_position_changes(project_id, change="up")
        with pytest.raises(ValidationFailed):
            await service.get_position_changes(project_id, limit=501)

    assert all_changes.kind == "keywords"
    assert all_changes.domain == "own.ru"
    assert all_changes.source == "semrush"
    assert len(all_changes.items) == 4
    assert all_changes.summary.model_dump() == {"new": 1, "lost": 1, "rise": 1, "fall": 1}
    assert stored[0].subject == "own.ru"
    assert stored[0].payload["kind"] == "keywords"
    assert rises.source == "stored"
    assert [item.keyword for item in rises.items] == ["монтаж пластиковых окон"]
    assert rises.summary.model_dump() == {"new": 1, "lost": 1, "rise": 1, "fall": 1}
    assert pages.kind == "pages"
    assert pages.source == "semrush"
    assert fake.change_calls == [
        ("keywords", "own.ru", None, 100, 0),
        ("pages", "own.ru", None, 100, 0),
    ]


async def test_analysis_and_brief_use_saved_semrush_insights(
    database: Database,
    settings: Settings,
) -> None:
    from research_panel.models.enums import Actor
    from research_panel.models.semrush import SemrushInsight
    from research_panel.repositories.content_brief import ContentBriefRepository
    from research_panel.schemas.brief import ContentBriefCreate
    from research_panel.services.brief import BriefService
    from research_panel.services.run import RunService
    from research_panel.services.semrush_insights import normalize_page_url
    from tests.scenario import prepare_project, provider_set, run_research

    project_id = await prepare_project(
        database,
        settings,
        project_kwargs={"site_url": "https://own.ru"},
    )
    providers, _ = provider_set()
    run_id = await run_research(database, settings, project_id, providers)
    async with database.session() as session:
        baseline = await RunService(session, settings).get_analysis(run_id)
    cluster = baseline.clusters[0]
    keyword = cluster.main_keyword
    gap_keyword = baseline.gaps[0].keyword if baseline.gaps else keyword
    url = normalize_page_url(f"https://own.ru/{keyword.replace(' ', '-')}")
    month = _month_offset(0)
    now = datetime.now(tz=UTC)
    async with database.session() as session:
        repository = SemrushInsightRepository(session)
        await repository.upsert(
            SemrushInsight(
                project_id=project_id,
                kind="pages",
                subject="own.ru",
                payload={
                    "domain": "own.ru",
                    "month": month,
                    "limit": 100,
                    "offset": 0,
                    "items": [
                        {
                            "url": url,
                            "organic_positions": 120,
                            "organic_traffic": 2500,
                            "traffic_percent": 12.5,
                            "intent_breakdown": {"commercial": 4},
                        }
                    ],
                },
                fetched_at=now,
            )
        )
        await repository.upsert(
            SemrushInsight(
                project_id=project_id,
                kind="url_keywords",
                subject=url,
                payload={
                    "url": url,
                    "month": month,
                    "limit": 100,
                    "offset": 0,
                    "items": [
                        {
                            "keyword": keyword,
                            "position": 5,
                            "position_previous": 7,
                            "volume": 12000,
                            "keyword_difficulty": 47,
                            "intents": ["commercial"],
                            "traffic": 450,
                            "url": url,
                        }
                    ],
                },
                fetched_at=now,
            )
        )
        await repository.upsert(
            SemrushInsight(
                project_id=project_id,
                kind="gap",
                subject="site1.ru",
                payload={
                    "competitor": "site1.ru",
                    "own_domain": "own.ru",
                    "gap_type": "missing",
                    "month": month,
                    "limit": 50,
                    "offset": 0,
                    "items": [
                        {
                            "keyword": gap_keyword,
                            "gap_type": "missing",
                            "competitor_position": 7,
                            "own_position": None,
                            "competitor_url": "https://site1.ru/pvh",
                            "own_url": None,
                            "volume": 12000,
                            "keyword_difficulty": 52,
                            "intents": ["commercial"],
                        }
                    ],
                },
                fetched_at=now,
            )
        )
        await repository.upsert(
            SemrushInsight(
                project_id=project_id,
                kind="changes_keywords",
                subject="own.ru",
                payload={
                    "kind": "keywords",
                    "domain": "own.ru",
                    "month": month,
                    "limit": 100,
                    "offset": 0,
                    "items": [
                        {
                            "keyword": keyword,
                            "url": url,
                            "position": 12,
                            "position_previous": 18,
                            "change": "rise",
                        }
                    ],
                    "summary": {"new": 0, "lost": 0, "rise": 1, "fall": 0},
                },
                fetched_at=now,
            )
        )
        await session.commit()

    async with database.session() as session:
        enriched = await RunService(session, settings).get_analysis(run_id)
    enriched_cluster = next(item for item in enriched.clusters if item.id == cluster.id)
    assert [page.url for page in enriched_cluster.target_pages] == [url]
    assert enriched_cluster.target_pages[0].organic_traffic == 2500
    assert any(entry.url == url and keyword in entry.keywords for entry in enriched_cluster.cannibalization)
    gap = next(item for item in enriched.gaps if item.keyword == gap_keyword)
    assert gap.source == "semrush_gap"
    assert gap.competitor_url == "https://site1.ru/pvh"
    assert gap.keyword_difficulty == 52
    assert gap.intents == ["commercial"]
    assert [item.keyword for item in enriched.quick_wins] == [keyword]
    assert enriched.quick_wins[0].position == 12

    async with database.session() as session:
        brief = await BriefService(session, settings).start(
            run_id,
            ContentBriefCreate(cluster_id=cluster.id, target_url=url),
            actor=Actor.UI,
        )
        stored = await ContentBriefRepository(session).get(brief.id)
    assert stored is not None
    assert "Существующие страницы кластера:" in stored.prompt
    assert url in stored.prompt
    assert f"Текущие ключи URL {url}:" in stored.prompt
    assert "Возможная каннибализация:" in stored.prompt


async def test_refresh_bypasses_provider_transport_cache_for_all_insights(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _project(auth_client)
    await _configure(database, settings)
    month = _month_offset(0)
    fake = FakeSemrush(
        metrics={
            "пластиковые окна": KeywordMetricData(
                keyword="пластиковые окна",
                search_volume=18100,
                keyword_difficulty=47,
            ),
            "монтаж окон": KeywordMetricData(
                keyword="монтаж окон",
                search_volume=3200,
                keyword_difficulty=33,
            ),
        },
        summary_data=DomainMetricData(
            month=month,
            rank=12,
            organic_positions=4500,
            organic_traffic=120000,
        ),
        backlinks_data=DomainBacklinksData(
            score=42.5,
            backlinks_count=1200,
            domains_count=150,
        ),
        serp_rows=[SerpResultData(position=1, domain="competitor.ru", url="https://competitor.ru/okna")],
        gap_rows=[
            KeywordGapData(
                keyword="монтаж пластиковых окон",
                gap_type="missing",
                competitor_position=3,
                volume=3200,
            )
        ],
        page_rows=[DomainPageData(url="https://own.ru/okna", organic_positions=120, organic_traffic=2500)],
        url_keyword_rows=[
            UrlKeywordData(keyword="пластиковые окна", position=3, volume=12000, url="https://own.ru/okna")
        ],
        change_rows=[
            PositionChangeData(
                change="rise",
                keyword="монтаж пластиковых окон",
                position=12,
                position_previous=18,
            )
        ],
    )
    factory = FakeFactory(ProviderSet(semrush=fake))
    async with database.session() as session:
        service = SemRushInsightsService(session, settings, provider_factory=factory)
        calls: list[Callable[[bool], Awaitable[object]]] = [
            lambda refresh: service.get_keyword_metrics(project_id, refresh=refresh),
            lambda refresh: service.get_domain_overview(
                project_id,
                months=1,
                refresh=refresh,
            ),
            lambda refresh: service.get_domain_backlinks(project_id, refresh=refresh),
            lambda refresh: service.get_serp_features(project_id, refresh=refresh),
            lambda refresh: service.get_keyword_gap(
                project_id,
                competitor="competitor.ru",
                refresh=refresh,
            ),
            lambda refresh: service.get_domain_pages(project_id, refresh=refresh),
            lambda refresh: service.get_url_keywords(
                project_id,
                url="https://own.ru/okna",
                refresh=refresh,
            ),
            lambda refresh: service.get_position_changes(project_id, refresh=refresh),
        ]

        def counts() -> dict[str, int]:
            return {
                "metrics": len(fake.metric_calls),
                "summary": len(fake.summary_calls),
                "backlinks": len(fake.backlinks_calls),
                "serp": len(fake.serp_calls),
                "gap": len(fake.gap_calls),
                "pages": len(fake.page_calls),
                "url": len(fake.url_keyword_calls),
                "changes": len(fake.change_calls),
            }

        for call in calls:
            await call(False)
        first_counts = counts()
        assert factory.use_cache_flags == [True] * len(calls)

        factory.use_cache_flags.clear()
        for call in calls:
            await call(False)
        assert counts() == first_counts
        assert factory.use_cache_flags == []

        factory.use_cache_flags.clear()
        for call in calls:
            await call(True)

    assert factory.use_cache_flags == [False] * len(calls)
    assert counts() == {name: value + 1 for name, value in first_counts.items()}
