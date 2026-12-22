"""SemRush competitor discovery modes and automatic competitor keywords."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.models.audit_log import AuditLog
from research_panel.models.enums import ServiceName
from research_panel.providers.base import (
    CompetitorDomain,
    DomainKeyword,
    PhraseCompetitor,
    ProviderError,
    ProviderKind,
    SerpItem,
    SerpResult,
)
from research_panel.providers.breaker import ProviderCooldown
from research_panel.providers.cache import MemoryCache
from research_panel.providers.registry import ProviderSet
from research_panel.tasks.research import run_competitor_discovery_task
from tests.conftest import add_service_setting, create_project
from tests.fakes import FakeFactory, FakeKeys, FakeSemrush, FakeSerp, RecordingDispatcher


@pytest.fixture
async def discovery_dispatcher(app: FastAPI) -> AsyncIterator[RecordingDispatcher]:
    dispatcher = RecordingDispatcher()
    app.state.dispatcher = dispatcher
    yield dispatcher


def _domain_keyword(text: str, volume: int) -> DomainKeyword:
    return DomainKeyword(
        keyword=text,
        position=1,
        volume=volume,
        volume_source="google",
        url="https://competitor.ru/",
        traffic=1.0,
        traffic_source="semrush",
        source="semrush",
    )


def _phrase(domain: str, position: int) -> PhraseCompetitor:
    return PhraseCompetitor(
        domain=domain,
        position=position,
        url=f"https://{domain}/page",
        source="semrush",
    )


async def _enable_semrush(database: Database, settings: Settings) -> None:
    async with database.session() as session:
        await add_service_setting(session, settings, ServiceName.SEMRUSH, "semrush-test-key")


async def _run(
    discovery_id: int,
    *,
    settings: Settings,
    provider_set: ProviderSet,
) -> None:
    await asyncio.to_thread(
        run_competitor_discovery_task,
        discovery_id,
        settings=settings,
        provider_factory=FakeFactory(provider_set),
    )


async def test_semrush_mode_discovers_top_candidates_and_repeat_is_idempotent(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    await _enable_semrush(database, settings)
    project = await create_project(auth_client, site_url="https://own.ru", queries=["seo продвижение"])
    phrase_domains = [_phrase("own.ru", 1), _phrase("blog.own.ru", 2)]
    phrase_domains.extend(_phrase(f"comp{index}.ru", index + 1) for index in range(60))
    phrase_domains.append(_phrase("WWW.comp1.ru", 70))
    semrush = FakeSemrush(
        phrase_results={"разработка ии агентов": phrase_domains},
        competitors=[],
    )

    started = await auth_client.post(
        f"/api/projects/{project['id']}/competitors/discover",
        json={"mode": "semrush", "query": "разработка ии агентов", "include_keywords": False},
    )
    assert started.status_code == 202, started.text
    assert started.json()["mode"] == "semrush"
    await _run(started.json()["id"], settings=settings, provider_set=ProviderSet(semrush=semrush))

    latest = await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")
    assert latest.status_code == 200, latest.text
    body = latest.json()
    assert body["mode"] == "semrush"
    assert body["status"] == "success"
    assert body["source_statuses"]["semrush_query"]["status"] == "success"
    assert body["source_statuses"]["semrush"]["status"] == "empty"
    assert body["source_statuses"]["serpapi"]["status"] == "disabled"
    assert body["source_statuses"]["keysso"]["status"] == "disabled"
    assert body["stats"]["keywords"]["status"] == "disabled"
    assert body["stats"]["candidates"] <= 50
    assert 0 < body["stats"]["auto_added"] <= 30
    candidates = body["candidates"]
    domains = [item["domain"] for item in candidates]
    assert "own.ru" not in domains
    assert "blog.own.ru" not in domains
    assert domains.count("comp1.ru") == 1
    assert all(item["sources"] == ["semrush"] for item in candidates)
    assert all(item["reason"] for item in candidates)
    assert all(item["score"] is not None for item in candidates)
    scores = [item["score"] for item in candidates]
    assert scores == sorted(scores, reverse=True)
    assert semrush.phrase_calls == ["разработка ии агентов"]

    competitors = (await auth_client.get(f"/api/projects/{project['id']}/competitors")).json()
    auto = [item for item in competitors if item["source"] == "auto"]
    assert len(auto) == body["stats"]["auto_added"]
    assert len(auto) <= 30
    assert all(item["score"] is not None for item in auto)

    repeated = await auth_client.post(
        f"/api/projects/{project['id']}/competitors/discover",
        json={"mode": "semrush", "query": "разработка ии агентов", "include_keywords": False},
    )
    assert repeated.status_code == 202, repeated.text
    await _run(repeated.json()["id"], settings=settings, provider_set=ProviderSet(semrush=semrush))
    second = (await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")).json()
    assert second["id"] == repeated.json()["id"]
    assert second["stats"]["auto_added"] == 0
    assert len(second["candidates"]) == len(candidates)
    competitors_after = (await auth_client.get(f"/api/projects/{project['id']}/competitors")).json()
    assert len(competitors_after) == len(competitors)


async def test_semrush_mode_uses_main_project_query_without_query_param(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    await _enable_semrush(database, settings)
    project = await create_project(auth_client, queries=["SEO продвижение"])
    semrush = FakeSemrush(phrase_results={"SEO продвижение": [_phrase("competitor.ru", 1)]})

    started = await auth_client.post(
        f"/api/projects/{project['id']}/competitors/discover",
        json={"mode": "semrush", "include_keywords": False},
    )
    assert started.status_code == 202, started.text
    await _run(started.json()["id"], settings=settings, provider_set=ProviderSet(semrush=semrush))

    body = (await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")).json()
    assert body["status"] == "success"
    assert semrush.phrase_calls == ["SEO продвижение"]
    assert [item["domain"] for item in body["candidates"]] == ["competitor.ru"]


async def test_semrush_single_query_autoadds_more_than_ten_by_score(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    await _enable_semrush(database, settings)
    project = await create_project(auth_client, queries=["seo"])
    phrase_domains = [_phrase(f"rank{index}.ru", index) for index in range(1, 26)]
    semrush = FakeSemrush(phrase_results={"seed": phrase_domains})

    started = await auth_client.post(
        f"/api/projects/{project['id']}/competitors/discover",
        json={"mode": "semrush", "query": "seed", "include_keywords": False},
    )
    assert started.status_code == 202, started.text
    await _run(started.json()["id"], settings=settings, provider_set=ProviderSet(semrush=semrush))

    body = (await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")).json()
    assert body["status"] == "success"
    assert body["stats"]["candidates"] == 25
    assert body["stats"]["auto_added"] == 25
    assert body["stats"]["suggestions"] == 0
    by_domain = {item["domain"]: item for item in body["candidates"]}
    assert by_domain["rank25.ru"]["status"] == "auto_added"
    assert all(item["status"] == "auto_added" for item in body["candidates"])
    scores = [item["score"] for item in body["candidates"]]
    assert scores == sorted(scores, reverse=True)
    assert scores[0] > scores[-1] >= 0.5
    competitors = (await auth_client.get(f"/api/projects/{project['id']}/competitors")).json()
    assert len(competitors) == 25
    assert all(item["source"] == "auto" for item in competitors)


async def test_semrush_mode_respects_thirty_valid_competitors_limit(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    await _enable_semrush(database, settings)
    project = await create_project(auth_client, queries=["seo"])
    manual_urls = [f"https://manual{index}.ru" for index in range(25)]
    added = await auth_client.post(
        f"/api/projects/{project['id']}/competitors",
        json={"urls": manual_urls},
    )
    assert added.status_code == 201, added.text
    phrase_domains = [_phrase(f"top{index}.ru", index % 10 + 1) for index in range(12)]
    semrush = FakeSemrush(phrase_results={"seed": phrase_domains})

    started = await auth_client.post(
        f"/api/projects/{project['id']}/competitors/discover",
        json={"mode": "semrush", "query": "seed", "include_keywords": False},
    )
    assert started.status_code == 202, started.text
    await _run(started.json()["id"], settings=settings, provider_set=ProviderSet(semrush=semrush))

    body = (await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")).json()
    assert body["status"] == "success"
    assert body["stats"]["auto_added"] == 5
    assert body["stats"]["valid_competitors"] == 30
    statuses = [item["status"] for item in body["candidates"]]
    assert statuses.count("auto_added") == 5
    assert statuses.count("pending") == 7
    competitors = (await auth_client.get(f"/api/projects/{project['id']}/competitors")).json()
    assert len(competitors) == 30
    assert sum(1 for item in competitors if item["source"] == "manual") == 25
    assert sum(1 for item in competitors if item["source"] == "auto") == 5


async def test_semrush_auto_keywords_dedupe_sort_and_repeat(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    await _enable_semrush(database, settings)
    project = await create_project(
        auth_client,
        queries=["Разработка ИИ агентов", "SEO услуги Москва"],
    )
    main_query_id = project["main_query_id"]
    semrush = FakeSemrush(
        phrase_results={"разработка ии агентов": [_phrase("competitor.ru", 1)]},
        domain={
            "competitor.ru": [
                _domain_keyword("разработка  ии агентов", 5000),
                _domain_keyword("seo услуги москва", 1000),
                _domain_keyword("разработка ии агентов цена", 1200),
                _domain_keyword("ии агенты для бизнеса", 3000),
                _domain_keyword("создание ии агентов", 3000),
                _domain_keyword("чат бот для сайта", 3000),
                _domain_keyword("дом ростов", 9999),
                _domain_keyword("x" * 301, 100),
                _domain_keyword("   ", 100),
            ]
        },
    )

    started = await auth_client.post(
        f"/api/projects/{project['id']}/competitors/discover",
        json={"mode": "semrush", "query": "разработка ии агентов"},
    )
    assert started.status_code == 202, started.text
    await _run(started.json()["id"], settings=settings, provider_set=ProviderSet(semrush=semrush))

    body = (await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")).json()
    assert body["status"] == "success"
    keywords = body["stats"]["keywords"]
    assert keywords["status"] == "success"
    assert keywords["added"] == 3
    assert keywords["candidates"] == 3
    assert keywords["duplicates"] == 1
    assert keywords["skipped_invalid"] == 2
    assert keywords["skipped_irrelevant"] == 3
    assert keywords["skipped_limit"] == 0
    assert keywords["remaining"] == 195
    assert keywords["added_items"] == [
        "разработка ии агентов цена",
        "ии агенты для бизнеса",
        "создание ии агентов",
    ]
    assert body["source_statuses"]["keywords"] == {"status": "success", "items": 3}

    queries = (await auth_client.get(f"/api/projects/{project['id']}/queries")).json()
    assert [item["text"] for item in queries] == [
        "Разработка ИИ агентов",
        "SEO услуги Москва",
        "разработка ии агентов цена",
        "ии агенты для бизнеса",
        "создание ии агентов",
    ]
    main = next(item for item in queries if item["is_main"])
    assert main["id"] == main_query_id
    assert all(not item["is_main"] for item in queries[2:])
    async with database.session() as session:
        audits = (
            (await session.execute(select(AuditLog).where(AuditLog.action == "query.add"))).scalars().all()
        )
    assert len(audits) == 1
    assert audits[0].actor.value == "ui"
    assert audits[0].payload["added"] == 3
    assert audits[0].payload["source"] == "competitor_discovery"

    repeated = await auth_client.post(
        f"/api/projects/{project['id']}/competitors/discover",
        json={"mode": "semrush", "query": "разработка ии агентов"},
    )
    assert repeated.status_code == 202, repeated.text
    await _run(repeated.json()["id"], settings=settings, provider_set=ProviderSet(semrush=semrush))
    second = (await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")).json()
    assert second["status"] == "success"
    assert second["stats"]["auto_added"] == 0
    second_keywords = second["stats"]["keywords"]
    assert second_keywords["added"] == 0
    assert second_keywords["duplicates"] == 4
    assert second_keywords["skipped_invalid"] == 2
    assert second_keywords["skipped_irrelevant"] == 3
    assert second_keywords["added_items"] == []
    queries_after = (await auth_client.get(f"/api/projects/{project['id']}/queries")).json()
    assert len(queries_after) == 5
    async with database.session() as session:
        audits_after = (
            (await session.execute(select(AuditLog).where(AuditLog.action == "query.add"))).scalars().all()
        )
    assert len(audits_after) == 1


async def test_auto_keywords_stop_at_two_hundred_queries(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    await _enable_semrush(database, settings)
    project = await create_project(
        auth_client,
        queries=[f"запрос {index}" for index in range(190)],
    )
    keywords = [_domain_keyword(f"разработка ии агентов {index}", 1000 - index) for index in range(1, 51)]
    keywords.append(_domain_keyword("разработка ии агентов " + "y" * 301, 9999))
    semrush = FakeSemrush(
        phrase_results={"разработка ии агентов": [_phrase("big.ru", 1)]},
        domain={"big.ru": keywords},
    )

    started = await auth_client.post(
        f"/api/projects/{project['id']}/competitors/discover",
        json={"mode": "semrush", "query": "разработка ии агентов"},
    )
    assert started.status_code == 202, started.text
    await _run(started.json()["id"], settings=settings, provider_set=ProviderSet(semrush=semrush))

    body = (await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")).json()
    assert body["status"] == "success"
    stats = body["stats"]["keywords"]
    assert stats["added"] == 10
    assert stats["candidates"] == 50
    assert stats["skipped_limit"] == 40
    assert stats["skipped_invalid"] == 1
    assert stats["remaining"] == 0
    assert stats["added_items"] == [f"разработка ии агентов {index}" for index in range(1, 11)]
    queries = (await auth_client.get(f"/api/projects/{project['id']}/queries")).json()
    assert len(queries) == 200
    assert queries[0]["text"] == "запрос 0"
    assert queries[0]["is_main"] is True


async def test_auto_keywords_skip_when_two_hundred_queries_already_exist(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    await _enable_semrush(database, settings)
    project = await create_project(
        auth_client,
        queries=[f"запрос {index}" for index in range(200)],
    )
    semrush = FakeSemrush(
        phrase_results={"seed": [_phrase("big.ru", 1)]},
        domain={"big.ru": [_domain_keyword("ключ", 1000)]},
    )

    started = await auth_client.post(
        f"/api/projects/{project['id']}/competitors/discover",
        json={"mode": "semrush", "query": "seed"},
    )
    assert started.status_code == 202, started.text
    await _run(started.json()["id"], settings=settings, provider_set=ProviderSet(semrush=semrush))

    body = (await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")).json()
    assert body["status"] == "success"
    stats = body["stats"]["keywords"]
    assert stats["status"] == "skipped"
    assert stats["reason"] == "limit_reached"
    assert stats["added"] == 0
    assert stats["requests"] == 0
    assert stats["remaining"] == 0
    assert body["source_statuses"]["keywords"]["status"] == "skipped"
    assert body["source_statuses"]["keywords"]["reason"] == "limit_reached"
    assert semrush.domain_calls == []
    queries = (await auth_client.get(f"/api/projects/{project['id']}/queries")).json()
    assert len(queries) == 200


async def test_semrush_mode_rejects_disabled_and_unconfigured_module(
    auth_client: AsyncClient,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client, queries=["seo"])
    disabled = await auth_client.patch("/api/modules/semrush", json={"enabled": False})
    assert disabled.status_code == 200, disabled.text

    blocked = await auth_client.post(
        f"/api/projects/{project['id']}/competitors/discover",
        json={"mode": "semrush", "query": "разработка ии агентов"},
    )
    assert blocked.status_code == 422
    error = blocked.json()["error"]
    assert error["code"] == "module_not_available"
    assert error["details"] == {"module": "semrush"}
    assert "SemRush" in error["message"]
    assert discovery_dispatcher.discoveries == []

    await auth_client.patch("/api/modules/semrush", json={"enabled": True})
    unconfigured = await auth_client.post(
        f"/api/projects/{project['id']}/competitors/discover",
        json={"mode": "semrush", "query": "разработка ии агентов"},
    )
    assert unconfigured.status_code == 422
    assert unconfigured.json()["error"]["code"] == "module_not_available"
    assert discovery_dispatcher.discoveries == []


async def test_combined_discovery_with_disabled_semrush_uses_serp_and_keysso(
    auth_client: AsyncClient,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client, site_url="https://own.ru", queries=["seo"])
    disabled = await auth_client.patch("/api/modules/semrush", json={"enabled": False})
    assert disabled.status_code == 200, disabled.text
    serp = FakeSerp(
        result=SerpResult(
            organic=[
                SerpItem(1, "https://strong.ru/seo", "strong.ru", "SEO", "snippet"),
                SerpItem(5, "https://other.ru/", "other.ru", "Other", "snippet"),
            ]
        )
    )
    keys = FakeKeys(
        competitors=[CompetitorDomain(domain="strong.ru", source="keysso", theme=40.0, common_keywords=10)],
        organic={
            "strong.ru": [
                DomainKeyword("seo продвижение", 1, 500, "wordstat", "/", None, None, "keysso"),
                DomainKeyword("уборка квартир", 2, 900, "wordstat", "/", None, None, "keysso"),
            ]
        },
    )
    semrush = FakeSemrush(
        phrase_results={"seo": [_phrase("blocked.ru", 1)]},
        competitors=[CompetitorDomain(domain="blocked.ru", source="semrush", common_keywords=30)],
        domain={"strong.ru": [_domain_keyword("не добавлять", 100)]},
    )

    started = await auth_client.post(f"/api/projects/{project['id']}/competitors/discover")
    assert started.status_code == 202, started.text
    assert started.json()["mode"] == "combined"
    await _run(
        started.json()["id"],
        settings=settings,
        provider_set=ProviderSet(serpapi=serp, keysso=keys, semrush=semrush),
    )

    body = (await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")).json()
    assert body["status"] == "success"
    assert body["source_statuses"]["semrush"]["status"] == "disabled"
    assert body["source_statuses"]["semrush_query"]["status"] == "disabled"
    assert semrush.calls == 0
    assert semrush.phrase_calls == []
    assert semrush.domain_calls == []
    candidates = {item["domain"]: item for item in body["candidates"]}
    assert "blocked.ru" not in candidates
    assert candidates["strong.ru"]["status"] == "auto_added"
    assert candidates["strong.ru"]["sources"] == ["serp", "keysso"]
    assert body["stats"]["keywords"]["added"] == 1
    assert body["stats"]["keywords"]["skipped_irrelevant"] == 1
    assert body["stats"]["keywords"]["added_items"] == ["seo продвижение"]
    assert keys.calls == 1


async def test_auto_keywords_filter_gbo_garbage_and_rank_by_relevance(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    await _enable_semrush(database, settings)
    project = await create_project(auth_client, queries=["установка гбо"])
    semrush = FakeSemrush(
        phrase_results={"установка гбо": [_phrase("gbo-comp.ru", 1)]},
        domain={
            "gbo-comp.ru": [
                _domain_keyword("дом ростов", 99999),
                _domain_keyword("дом ру", 90000),
                _domain_keyword("машина", 80000),
                _domain_keyword("мерседес", 70000),
                _domain_keyword("kia k5", 60000),
                _domain_keyword("lenkino", 50000),
                _domain_keyword("проверка авто", 40000),
                _domain_keyword("авто ру", 30000),
                _domain_keyword("дром", 20000),
                _domain_keyword("установка гбо цена", 5000),
                _domain_keyword("гбо 4 поколение", 3000),
                _domain_keyword("установка газобаллонного оборудования", 2000),
                _domain_keyword("гбо на авто", 1000),
            ]
        },
    )

    started = await auth_client.post(
        f"/api/projects/{project['id']}/competitors/discover",
        json={"mode": "semrush", "query": "установка гбо"},
    )
    assert started.status_code == 202, started.text
    await _run(started.json()["id"], settings=settings, provider_set=ProviderSet(semrush=semrush))

    body = (await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")).json()
    assert body["status"] == "success"
    keywords = body["stats"]["keywords"]
    assert keywords["added"] == 4
    assert keywords["skipped_irrelevant"] == 9
    assert keywords["skipped_invalid"] == 0
    assert keywords["added_items"] == [
        "установка гбо цена",
        "установка газобаллонного оборудования",
        "гбо 4 поколение",
        "гбо на авто",
    ]
    queries = (await auth_client.get(f"/api/projects/{project['id']}/queries")).json()
    assert [item["text"] for item in queries] == [
        "установка гбо",
        "установка гбо цена",
        "установка газобаллонного оборудования",
        "гбо 4 поколение",
        "гбо на авто",
    ]
    for garbage in ("дом ростов", "дом ру", "машина", "мерседес", "kia k5", "lenkino", "дром"):
        assert garbage not in [item["text"] for item in queries]


async def test_semrush_cooldown_keeps_other_candidates_partial(
    auth_client: AsyncClient,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    project = await create_project(auth_client, site_url="https://own.ru", queries=["seo"])
    cooldown = ProviderCooldown(MemoryCache())
    await cooldown.trip("semrush", "auth_failed", "ключ отклонён", ttl=3600)
    serp = FakeSerp(
        result=SerpResult(organic=[SerpItem(1, "https://strong.ru/seo", "strong.ru", "SEO", "snippet")])
    )
    keys = FakeKeys(
        competitors=[CompetitorDomain(domain="strong.ru", source="keysso", theme=40.0, common_keywords=10)]
    )
    semrush = FakeSemrush(error=ProviderError(ProviderKind.AUTH, "не должен вызываться", provider="semrush"))

    started = await auth_client.post(f"/api/projects/{project['id']}/competitors/discover")
    assert started.status_code == 202, started.text
    provider_set = ProviderSet(serpapi=serp, keysso=keys, semrush=semrush)
    provider_set.cooldown = cooldown
    await _run(started.json()["id"], settings=settings, provider_set=provider_set)

    body = (await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")).json()
    assert body["status"] == "partial"
    assert body["source_statuses"]["semrush"]["status"] == "error"
    assert body["source_statuses"]["semrush"]["code"] == "cooldown"
    assert body["source_statuses"]["semrush_query"]["status"] == "error"
    assert body["source_statuses"]["semrush_query"]["code"] == "cooldown"
    assert semrush.calls == 0
    assert semrush.phrase_calls == []
    assert semrush.domain_calls == []
    candidates = {item["domain"]: item for item in body["candidates"]}
    assert candidates["strong.ru"]["status"] == "auto_added"
    assert body["stats"]["auto_added"] == 1
    assert body["stats"]["failed_sources"] == ["semrush"]
    assert set(body["stats"]["alive_sources"]) == {"keysso", "serpapi"}


async def test_semrush_keyword_stage_error_keeps_added_competitors(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
    discovery_dispatcher: RecordingDispatcher,
) -> None:
    await _enable_semrush(database, settings)
    project = await create_project(auth_client, queries=["seo"])
    semrush = FakeSemrush(
        phrase_results={"seed": [_phrase("competitor.ru", 1)]},
        domain_error=ProviderError(ProviderKind.AUTH, "ключ SemRush отклонён", provider="semrush"),
    )

    started = await auth_client.post(
        f"/api/projects/{project['id']}/competitors/discover",
        json={"mode": "semrush", "query": "seed"},
    )
    assert started.status_code == 202, started.text
    await _run(started.json()["id"], settings=settings, provider_set=ProviderSet(semrush=semrush))

    body = (await auth_client.get(f"/api/projects/{project['id']}/competitors/discoveries/latest")).json()
    assert body["status"] == "partial"
    assert body["source_statuses"]["keywords"]["status"] == "error"
    assert "ключ SemRush отклонён" in body["source_statuses"]["keywords"]["error"]
    assert body["stats"]["keywords"]["status"] == "error"
    assert body["stats"]["keywords"]["added"] == 0
    assert body["stats"]["auto_added"] == 1
    competitors = (await auth_client.get(f"/api/projects/{project['id']}/competitors")).json()
    assert [item["domain"] for item in competitors] == ["competitor.ru"]
