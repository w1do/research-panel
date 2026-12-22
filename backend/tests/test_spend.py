"""Provider spend accounting and limits."""

from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import func, select

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.core.exceptions import SpendLimitExceeded
from research_panel.models.app_settings import AppSettings
from research_panel.models.audit_log import AuditLog
from research_panel.models.project import Project
from research_panel.models.provider_spend import ProviderSpend
from research_panel.providers.cache import MemoryCache
from research_panel.providers.http import HttpTransport
from research_panel.services.spend import SpendService
from tests.provider_utils import json_response, mock_client


async def _spend_project(database: Database, settings: Settings) -> int:
    async with database.session() as session:
        project = Project(name=f"spend-{datetime.now(tz=UTC).timestamp()}", site_url="https://own.ru")
        session.add(project)
        await session.flush()
        project_id = project.id
        await session.commit()
    return project_id


async def _settings_row(database: Database, **values: object) -> None:
    async with database.session() as session:
        session.add(AppSettings(retention_days=365, **values))
        await session.commit()


async def test_spend_accumulates_breakdowns(database: Database, settings: Settings) -> None:
    project_id = await _spend_project(database, settings)
    await _settings_row(database, provider_spend_limits={"serpapi": 100}, provider_spend_warn_percent=80)
    async with database.session() as session:
        service = SpendService(session)
        await service.charge("serpapi", "search", credits=1, project_id=project_id)
        await service.charge("serpapi", "autocomplete", credits=2, project_id=project_id)
        await session.commit()
    async with database.session() as session:
        row = (
            await session.execute(select(ProviderSpend).where(ProviderSpend.provider == "serpapi"))
        ).scalar_one()
        summary = await SpendService(session).summary()

    assert row.requests == 2
    assert row.credits == 3
    assert row.projects[str(project_id)] == {"requests": 2, "credits": 3.0}
    assert row.operations["search"]["requests"] == 1
    assert row.operations["autocomplete"]["credits"] == 2
    provider = next(item for item in summary.providers if item["provider"] == "serpapi")
    assert provider["by_project"][0]["project_id"] == project_id
    assert provider["by_operation"][0]["operation"] == "autocomplete"


async def test_warning_is_sent_once(database: Database, settings: Settings) -> None:
    project_id = await _spend_project(database, settings)
    await _settings_row(database, provider_spend_limits={"serpapi": 10}, provider_spend_warn_percent=80)
    async with database.session() as session:
        service = SpendService(session)
        await service.charge("serpapi", "search", credits=8, project_id=project_id)
        await session.commit()
        await service.charge("serpapi", "search", credits=1, project_id=project_id)
        await session.commit()
    async with database.session() as session:
        warnings = (
            await session.execute(
                select(func.count()).select_from(AuditLog).where(AuditLog.action == "spend.warning")
            )
        ).scalar_one()
        row = (await session.execute(select(ProviderSpend))).scalar_one()

    assert warnings == 1
    assert row.warning_sent_at is not None


async def test_block_is_raised_and_audited_once(database: Database, settings: Settings) -> None:
    project_id = await _spend_project(database, settings)
    await _settings_row(database, provider_spend_limits={"serpapi": 2}, provider_spend_warn_percent=80)
    async with database.session() as session:
        await SpendService(session).charge("serpapi", "search", credits=2, project_id=project_id)
        await session.commit()
    async with database.session() as session:
        service = SpendService(session)
        with pytest.raises(SpendLimitExceeded) as error:
            await service.check("serpapi", "search", project_id=project_id)
        await session.commit()
    assert error.value.code == "spend_limit_exceeded"
    async with database.session() as session:
        service = SpendService(session)
        with pytest.raises(SpendLimitExceeded):
            await service.check("serpapi", "search", project_id=project_id)
        await session.commit()
    async with database.session() as session:
        blocked = (
            await session.execute(
                select(func.count()).select_from(AuditLog).where(AuditLog.action == "spend.blocked")
            )
        ).scalar_one()
        row = (await session.execute(select(ProviderSpend))).scalar_one()
    assert blocked == 1
    assert row.blocked_at is not None


async def test_project_limit_is_independent(database: Database, settings: Settings) -> None:
    project_id = await _spend_project(database, settings)
    async with database.session() as session:
        project = await session.get(Project, project_id)
        assert project is not None
        project.extra_features = {"spend_limits": {"serpapi": 2}}
        session.add(AppSettings(retention_days=365, provider_spend_limits={"serpapi": 100}))
        await session.commit()
    async with database.session() as session:
        service = SpendService(session)
        await service.charge("serpapi", "search", credits=2, project_id=project_id)
        await session.commit()
    async with database.session() as session:
        with pytest.raises(SpendLimitExceeded):
            await SpendService(session).check("serpapi", "search", project_id=project_id)
        await session.commit()


async def test_cache_hit_does_not_charge_or_check() -> None:
    class Meter:
        checks = 0
        charges = 0

        async def check(self, provider: str, operation: str, *, projected: float = 0.0) -> None:
            self.checks += 1

        async def charge(self, provider: str, operation: str, *, credits: float) -> None:
            self.charges += 1

    meter = Meter()
    cache = MemoryCache()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return json_response({"ok": True})

    async with mock_client(handler) as client:
        transport = HttpTransport(
            client,
            provider="serpapi",
            cache=cache,
            cache_ttl=60,
            meter=meter,
        )
        await transport.get("https://serpapi.test/search.json", params={"q": "x"}, request_timeout=10)
        await transport.get("https://serpapi.test/search.json", params={"q": "x"}, request_timeout=10)

    assert calls == 1
    assert meter.checks == 1
    assert meter.charges == 1


async def test_401_is_not_charged() -> None:
    class Meter:
        checks = 0
        charges = 0

        async def check(self, provider: str, operation: str, *, projected: float = 0.0) -> None:
            self.checks += 1

        async def charge(self, provider: str, operation: str, *, credits: float) -> None:
            self.charges += 1

    meter = Meter()
    async with mock_client(lambda request: json_response({"error": "bad key"}, 401)) as client:
        transport = HttpTransport(client, provider="serpapi", meter=meter)
        response = await transport.get("https://serpapi.test/search.json", params={}, request_timeout=10)

    assert response.status_code == 401
    assert meter.checks == 1
    assert meter.charges == 0


async def test_spend_api_shape_default_period_and_validation(
    auth_client: AsyncClient,
    database: Database,
    settings: Settings,
) -> None:
    from research_panel.services.spend import period_start

    project_id = await _spend_project(database, settings)
    await _settings_row(
        database,
        provider_spend_limits={"serpapi": 10},
        provider_spend_warn_percent=80,
    )
    async with database.session() as session:
        service = SpendService(session)
        await service.charge("serpapi", "search", credits=9, project_id=project_id)
        await session.commit()

    response = await auth_client.get("/api/spend")
    assert response.status_code == 200
    body = response.json()
    assert body["period"] == period_start().strftime("%Y-%m")
    assert body["warn_percent"] == 80
    serpapi = next(item for item in body["providers"] if item["provider"] == "serpapi")
    assert serpapi["requests"] == 1
    assert serpapi["credits"] == 9
    assert serpapi["limit"] == 10
    assert serpapi["percent"] == 90
    assert serpapi["state"] == "warning"
    assert serpapi["by_project"] == [
        {
            "project_id": project_id,
            "operation": None,
            "requests": 1,
            "credits": 9,
            "limit": None,
            "percent": None,
            "state": "unlimited",
        }
    ]
    assert serpapi["by_operation"][0]["operation"] == "search"

    invalid = await auth_client.get("/api/spend?period=2026-13")
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "validation_failed"


async def test_blocked_meter_prevents_http_request() -> None:
    class BlockedMeter:
        async def check(self, provider: str, operation: str, *, projected: float = 0.0) -> None:
            raise SpendLimitExceeded("Лимит исчерпан")

        async def charge(self, provider: str, operation: str, *, credits: float) -> None:
            raise AssertionError("charge must not be called")

    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return json_response({})

    async with mock_client(handler) as client:
        transport = HttpTransport(client, provider="serpapi", meter=BlockedMeter())
        with pytest.raises(SpendLimitExceeded):
            await transport.get("https://serpapi.test/search.json", params={}, request_timeout=10)

    assert calls == 0


async def test_project_warning_and_block_are_audited(database: Database, settings: Settings) -> None:
    project_id = await _spend_project(database, settings)
    async with database.session() as session:
        project = await session.get(Project, project_id)
        assert project is not None
        project.extra_features = {"spend_limits": {"serpapi": 10}}
        session.add(AppSettings(retention_days=365, provider_spend_limits={"serpapi": 100}))
        await session.commit()
    async with database.session() as session:
        service = SpendService(session)
        await service.charge("serpapi", "search", credits=8, project_id=project_id)
        await session.commit()
    async with database.session() as session:
        service = SpendService(session)
        await service.charge("serpapi", "search", credits=2, project_id=project_id)
        await session.commit()
        with pytest.raises(SpendLimitExceeded):
            await service.check("serpapi", "search", project_id=project_id)
        await session.commit()
    async with database.session() as session:
        audits = (
            (
                await session.execute(
                    select(AuditLog).where(AuditLog.action.in_(["spend.warning", "spend.blocked"]))
                )
            )
            .scalars()
            .all()
        )
        row = (await session.execute(select(ProviderSpend))).scalar_one()

    project_audits = [item for item in audits if item.payload.get("scope") == "project"]
    assert {item.action for item in project_audits} == {"spend.warning", "spend.blocked"}
    project_data = row.projects[str(project_id)]
    assert project_data["warning_at"] is not None
    assert project_data["blocked_at"] is not None


async def test_by_project_breakdown_has_state_and_hides_zero(database: Database, settings: Settings) -> None:
    project_id = await _spend_project(database, settings)
    async with database.session() as session:
        project = await session.get(Project, project_id)
        assert project is not None
        project.extra_features = {"spend_limits": {"serpapi": 10}}
        session.add(AppSettings(retention_days=365, provider_spend_limits={"serpapi": 100}))
        await session.commit()
    async with database.session() as session:
        service = SpendService(session)
        await service.charge("serpapi", "search", credits=5, project_id=project_id)
        await service.charge("serpapi", "search", credits=1, project_id=0)
        await session.commit()
    async with database.session() as session:
        summary = await SpendService(session).summary()
    serpapi = next(item for item in summary.providers if item["provider"] == "serpapi")
    zero = next(item for item in serpapi["by_project"] if item["project_id"] is None)
    project_bucket = next(item for item in serpapi["by_project"] if item["project_id"] == project_id)
    assert zero["operation"] is None
    assert project_bucket["limit"] == 10
    assert project_bucket["percent"] == 50
    assert project_bucket["state"] == "ok"


async def test_projected_check_blocks_before_limit_exceeded(
    database: Database,
    settings: Settings,
) -> None:
    project_id = await _spend_project(database, settings)
    await _settings_row(
        database,
        provider_spend_limits={"semrush": 100},
        provider_spend_warn_percent=80,
    )
    async with database.session() as session:
        service = SpendService(session)
        await service.charge("semrush", "v4_domain_keywords", credits=10, project_id=project_id)
        await session.commit()
    async with database.session() as session:
        service = SpendService(session)
        await service.check("semrush", "v4_domain_keywords", project_id=project_id, projected=90)
        await session.commit()
    async with database.session() as session:
        service = SpendService(session)
        with pytest.raises(SpendLimitExceeded):
            await service.check("semrush", "v4_domain_keywords", project_id=project_id, projected=91)
        await session.commit()
    async with database.session() as session:
        blocked = (
            await session.execute(
                select(func.count()).select_from(AuditLog).where(AuditLog.action == "spend.blocked")
            )
        ).scalar_one()
        row = (await session.execute(select(ProviderSpend))).scalar_one()

    assert blocked == 1
    assert row.blocked_at is not None


async def test_transport_projected_check_prevents_request() -> None:
    checked: list[tuple[str, str, float]] = []
    calls = 0

    class Meter:
        async def check(self, provider: str, operation: str, *, projected: float = 0.0) -> None:
            checked.append((provider, operation, projected))
            if projected > 5:
                raise SpendLimitExceeded("Лимит исчерпан")

        async def charge(self, provider: str, operation: str, *, credits: float) -> None:
            raise AssertionError("charge must not be called")

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return json_response({"ok": True})

    async with mock_client(handler) as client:
        transport = HttpTransport(client, provider="semrush", meter=Meter())
        with pytest.raises(SpendLimitExceeded):
            await transport.get(
                "https://api.semrush.com/apis/v4/domain-analytics/v1/organic-search/keywords/monthly",
                params={"country": "ru", "limit": 10},
                request_timeout=10,
                projected_credits=100,
                credits_for_response=lambda response: 0.0,
            )

    assert calls == 0
    assert checked == [("semrush", "v4_domain_keywords", 100)]


async def test_transport_charges_actual_v4_rows_and_skips_failures() -> None:
    charges: list[tuple[str, str, float]] = []
    responses = [
        json_response({"meta": {"success": True}, "data": [{"keyword": "one"}, {"keyword": "two"}]}),
        json_response({"meta": {"success": False}, "error": {"code": 400}}, 400),
    ]

    class Meter:
        async def check(self, provider: str, operation: str, *, projected: float = 0.0) -> None:
            return None

        async def charge(self, provider: str, operation: str, *, credits: float) -> None:
            charges.append((provider, operation, credits))

    def handler(request: httpx.Request) -> httpx.Response:
        return responses.pop(0)

    def rows(response: httpx.Response) -> float:
        if response.status_code != 200:
            return 0.0
        data = response.json().get("data") or []
        return 20.0 * len(data)

    async with mock_client(handler) as client:
        transport = HttpTransport(client, provider="semrush", meter=Meter())
        first = await transport.get(
            "https://api.semrush.com/apis/v4/domain-analytics/v1/keywords/gap/monthly",
            params={"limit": 10},
            request_timeout=10,
            projected_credits=200,
            credits_for_response=rows,
        )
        second = await transport.get(
            "https://api.semrush.com/apis/v4/domain-analytics/v1/keywords/gap/monthly",
            params={"limit": 10},
            request_timeout=10,
            projected_credits=200,
            credits_for_response=rows,
        )

    assert first.status_code == 200
    assert second.status_code == 400
    assert charges == [("semrush", "v4_keyword_gap", 40.0)]
