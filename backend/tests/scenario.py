"""Reusable research scenarios with fake providers."""

from __future__ import annotations

import json
from typing import Any

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.models.enums import Actor, ServiceName
from research_panel.providers.base import (
    DashboardItem,
    DemandKeyword,
    DomainKeyword,
    KeywordDashboard,
    PageMeta,
    ProviderError,
    SerpItem,
    SerpResult,
)
from research_panel.schemas.project import ProjectCreate
from research_panel.schemas.research import ResearchRequest
from research_panel.services.project import ProjectService
from research_panel.services.research import ResearchService
from tests.conftest import add_service_setting, fixture_json
from tests.fakes import (
    FakeFactory,
    FakeKeys,
    FakeLlm,
    FakePages,
    FakeSemrush,
    FakeSerp,
    ScenarioProviders,
)


def llm_payload() -> dict[str, Any]:
    fixture: dict[str, Any] = fixture_json("llm_recommendation.json")
    payload: dict[str, Any] = json.loads(fixture["choices"][0]["message"]["content"])
    return payload


def serp_result() -> SerpResult:
    return SerpResult(
        organic=[
            SerpItem(1, "https://site1.ru/windows", "site1.ru", "Окна site1", "Описание site1"),
            SerpItem(2, "https://site2.ru/", "site2.ru", "Окна site2", "Описание site2"),
            SerpItem(3, "https://site3.ru/", "site3.ru", "Окна site3", "Описание site3"),
        ],
        paa=["Сколько стоит окно?"],
        related_searches=["окна цена"],
    )


def provider_set(
    *,
    semrush_empty: bool = False,
    keysso_error: ProviderError | None = None,
    llm_payload_override: dict[str, Any] | None = None,
    llm_error: ProviderError | None = None,
) -> tuple[ScenarioProviders, FakeLlm]:
    keysso = FakeKeys(
        organic={
            "site1.ru": [
                DomainKeyword("пластиковые окна", 3, 120000, "wordstat", "/windows", None, None, "keysso")
            ],
            "site2.ru": [DomainKeyword("монтаж окон", 5, 15000, "wordstat", "/", None, None, "keysso")],
        },
        dashboard=KeywordDashboard(
            keyword="пластиковые окна",
            volume=120000,
            top=[DashboardItem("site1.ru", 1, "/windows")],
        ),
        similar=[
            DemandKeyword("пластиковые окна цена", 12000, "keysso"),
            DemandKeyword("окна пвх купить", 8000, "keysso"),
        ],
        error=keysso_error,
    )
    semrush = FakeSemrush(
        domain={}
        if semrush_empty
        else {
            "site1.ru": [DomainKeyword("окна пвх", 7, 90000, "google", "/pvh", 12.5, "semrush", "semrush")],
            "site3.ru": [DomainKeyword("окна под ключ", 9, 7000, "google", "/", 3.2, "semrush", "semrush")],
        },
        related=[] if semrush_empty else [DemandKeyword("установка пластиковых окон", 8000, "semrush")],
        questions=[] if semrush_empty else [DemandKeyword("сколько стоит окно", 3000, "semrush")],
    )
    pages = FakePages(
        metas={
            "https://site1.ru/windows": PageMeta(
                url="https://site1.ru/windows",
                title="Окна под ключ",
                description="Описание конкурента",
                h1="Окна",
            )
        }
    )
    llm = FakeLlm(payload=llm_payload_override or llm_payload(), error=llm_error)
    return (
        ScenarioProviders(
            serpapi=FakeSerp(result=serp_result(), suggestions=["пластиковые окна москва"]),
            keysso=keysso,
            semrush=semrush,
            pages=pages,
            llm=llm,
        ),
        llm,
    )


async def prepare_project(
    database: Database,
    settings: Settings,
    *,
    with_services: bool = True,
    project_kwargs: dict[str, Any] | None = None,
) -> int:
    async with database.session() as session:
        if with_services:
            await add_service_setting(session, settings, ServiceName.SERPAPI, "serp-key")
            await add_service_setting(session, settings, ServiceName.KEYSSO, "keys-key")
            await add_service_setting(session, settings, ServiceName.SEMRUSH, "semrush-key")
            await add_service_setting(
                session,
                settings,
                ServiceName.LLM,
                "llm-key",
                model="test-model",
            )
        kwargs: dict[str, Any] = {"name": "Проект", "queries": ["пластиковые окна"]}
        kwargs.update(project_kwargs or {})
        project = await ProjectService(session).create_project(
            ProjectCreate(**kwargs),
            actor=Actor.UI,
        )
        return project.id


async def run_research(
    database: Database,
    settings: Settings,
    project_id: int,
    providers: ScenarioProviders,
    *,
    request: ResearchRequest | None = None,
) -> int:
    async with database.session() as session:
        service = ResearchService(
            session,
            settings,
            provider_factory=FakeFactory(providers),
        )
        summary = await service.start_research(project_id, request or ResearchRequest(), actor=Actor.UI)
        await service.execute_run(summary.id)
        return summary.id
