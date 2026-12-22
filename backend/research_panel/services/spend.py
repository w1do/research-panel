"""Provider spend accounting and monthly limits."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.core.db import Database
from research_panel.core.exceptions import SpendLimitExceeded, ValidationFailed
from research_panel.models.app_settings import (
    DEFAULT_PROVIDER_SPEND_LIMITS,
    DEFAULT_PROVIDER_SPEND_RATES,
    DEFAULT_PROVIDER_SPEND_WARN_PERCENT,
    AppSettings,
)
from research_panel.models.enums import Actor
from research_panel.models.project import Project
from research_panel.models.provider_spend import ProviderSpend
from research_panel.services.audit import AuditService

_PROVIDER_TITLES = {"serpapi": "SerpAPI", "keysso": "Keys.so", "semrush": "SemRush", "llm": "LLM"}
_MONTHS = (
    "январь",
    "февраль",
    "март",
    "апрель",
    "май",
    "июнь",
    "июль",
    "август",
    "сентябрь",
    "октябрь",
    "ноябрь",
    "декабрь",
)


@dataclass(frozen=True, slots=True)
class SpendSummary:
    """Aggregated spend for one calendar month."""

    period: str
    warn_percent: int
    providers: list[dict[str, Any]]


def period_start(now: datetime | None = None) -> date:
    """Return the first day of the UTC month containing ``now``."""
    current = now or datetime.now(tz=UTC)
    return date(current.year, current.month, 1)


def period_label(period: date) -> str:
    """Return a Russian month label for messages and API responses."""
    return f"{_MONTHS[period.month - 1]} {period.year}"


def operation_rate(provider: str, operation: str, overrides: dict[str, Any] | None) -> float:
    """Resolve a credit rate from defaults and app-settings overrides."""
    rates = dict(DEFAULT_PROVIDER_SPEND_RATES.get(provider, {}))
    if overrides and isinstance(overrides.get(provider), dict):
        rates.update({str(key): float(value) for key, value in overrides[provider].items()})
    return float(rates.get(operation, 1.0))


class SpendService:
    """Records provider usage and enforces global/project limits."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._audit = AuditService(session)

    async def check(
        self,
        provider: str,
        operation: str,
        *,
        project_id: int | None,
        projected: float = 0.0,
    ) -> None:
        """Raise when the provider or project has exhausted its monthly limit."""
        period = period_start()
        row = await self._locked_row(provider, period)
        settings = await self._app_settings()
        limits = _limits(settings)
        global_limit = limits.get(provider)
        project_limit = await self._project_limit(project_id, provider)
        global_credits = float(row.credits)
        project_credits = _project_credits(row.projects, project_id)
        global_limit_value = _limit_value(global_limit)
        project_limit_value = _limit_value(project_limit)
        projected_value = max(float(projected), 0.0)
        if projected_value > 0:
            exhausted = (
                global_limit_value is not None and global_credits + projected_value > global_limit_value
            )
            project_exhausted = (
                project_limit_value is not None and project_credits + projected_value > project_limit_value
            )
        else:
            exhausted = global_limit_value is not None and global_credits >= global_limit_value
            project_exhausted = project_limit_value is not None and project_credits >= project_limit_value
        if not exhausted and not project_exhausted:
            return
        limit = project_limit_value if project_exhausted else global_limit_value
        credits = project_credits if project_exhausted else global_credits
        reported_credits = credits + projected_value if projected_value > 0 else credits
        if exhausted and row.blocked_at is None:
            row.blocked_at = datetime.now(tz=UTC)
            await self._audit.record(
                actor=Actor.SYSTEM,
                action="spend.blocked",
                entity="provider_spend",
                entity_id=row.id,
                payload={
                    "scope": "provider",
                    "provider": provider,
                    "period": period.isoformat(),
                    "limit": limit,
                    "credits": reported_credits,
                    "operation": operation,
                },
            )
        if project_exhausted and project_id:
            projects = dict(row.projects or {})
            project_key = str(project_id)
            project_data = dict(projects.get(project_key) or {"requests": 0, "credits": 0.0})
            if project_data.get("blocked_at") is None:
                project_data["blocked_at"] = datetime.now(tz=UTC).isoformat()
                projects[project_key] = project_data
                row.projects = projects
                await self._audit.record(
                    actor=Actor.SYSTEM,
                    action="spend.blocked",
                    entity="provider_spend",
                    entity_id=row.id,
                    payload={
                        "scope": "project",
                        "project_id": project_id,
                        "provider": provider,
                        "period": period.isoformat(),
                        "limit": limit,
                        "credits": reported_credits,
                    },
                )
        message = (
            f"Лимит расходов {_PROVIDER_TITLES.get(provider, provider)} исчерпан: "
            f"{reported_credits:g} из {limit:g} кредитов "
            f"за {period_label(period)}. Увеличьте лимит в настройках."
        )
        raise SpendLimitExceeded(message)

    async def charge(
        self,
        provider: str,
        operation: str,
        *,
        credits: float,
        project_id: int | None,
    ) -> None:
        """Record one provider request and fire the warning once per period."""
        period = period_start()
        row = await self._locked_row(provider, period)
        settings = await self._app_settings()
        rate = operation_rate(provider, operation, _rates(settings))
        amount = float(credits if credits > 0 else rate)
        row.requests += 1
        row.credits = float(row.credits) + amount
        project_key = str(project_id or 0)
        projects = dict(row.projects or {})
        project = dict(projects.get(project_key) or {"requests": 0, "credits": 0.0})
        project["requests"] = int(project.get("requests", 0)) + 1
        project["credits"] = float(project.get("credits", 0.0)) + amount
        projects[project_key] = project
        row.projects = projects
        operations = dict(row.operations or {})
        item = dict(operations.get(operation) or {"requests": 0, "credits": 0.0})
        item["requests"] = int(item.get("requests", 0)) + 1
        item["credits"] = float(item.get("credits", 0.0)) + amount
        operations[operation] = item
        row.operations = operations
        limit = _limit_value(_limits(settings).get(provider))
        warn_percent = _warn_percent(settings)
        if (
            limit is not None
            and limit > 0
            and row.credits >= limit * warn_percent / 100
            and row.warning_sent_at is None
        ):
            row.warning_sent_at = datetime.now(tz=UTC)
            await self._audit.record(
                actor=Actor.SYSTEM,
                action="spend.warning",
                entity="provider_spend",
                entity_id=row.id,
                payload={
                    "scope": "provider",
                    "provider": provider,
                    "period": period.isoformat(),
                    "limit": limit,
                    "credits": row.credits,
                    "percent": round(row.credits / limit * 100, 2),
                },
            )
        project_limit = await self._project_limit(project_id, provider)
        if project_id and project_limit is not None and project_limit > 0:
            projects = dict(row.projects or {})
            project_key = str(project_id)
            project_data = dict(projects.get(project_key) or {"requests": 0, "credits": 0.0})
            if (
                project_data.get("warning_at") is None
                and float(project_data.get("credits", 0.0)) >= project_limit * warn_percent / 100
            ):
                project_data["warning_at"] = datetime.now(tz=UTC).isoformat()
                projects[project_key] = project_data
                row.projects = projects
                await self._audit.record(
                    actor=Actor.SYSTEM,
                    action="spend.warning",
                    entity="provider_spend",
                    entity_id=row.id,
                    payload={
                        "scope": "project",
                        "project_id": project_id,
                        "provider": provider,
                        "period": period.isoformat(),
                        "limit": project_limit,
                        "credits": project_data["credits"],
                        "percent": round(float(project_data["credits"]) / project_limit * 100, 2),
                    },
                )

    async def summary(self, period: date | None = None) -> SpendSummary:
        """Return provider spend and breakdowns for the requested month."""
        selected = period or period_start()
        settings = await self._app_settings()
        limits = _limits(settings)
        warn_percent = _warn_percent(settings)
        rows = {
            item.provider: item
            for item in (
                await self._session.execute(
                    select(ProviderSpend).where(ProviderSpend.period_start == selected)
                )
            )
            .scalars()
            .all()
        }
        providers: list[dict[str, Any]] = []
        for provider in ("serpapi", "keysso", "semrush", "llm"):
            row = rows.get(provider)
            credits = float(row.credits) if row is not None else 0.0
            limit = _limit_value(limits.get(provider))
            percent = round(credits / limit * 100, 1) if limit and limit > 0 else None
            if limit is None:
                state = "unlimited"
            elif credits >= limit:
                state = "blocked"
            elif percent is not None and percent >= warn_percent:
                state = "warning"
            else:
                state = "ok"
            projects = _breakdown(row.projects if row is not None else {})
            operations = _breakdown(row.operations if row is not None else {})
            project_rows = await self._projects([key for key in projects if key != "0"])
            providers.append(
                {
                    "provider": provider,
                    "requests": int(row.requests) if row is not None else 0,
                    "credits": round(credits, 3),
                    "limit": limit,
                    "percent": percent,
                    "state": state,
                    "by_project": [
                        _project_breakdown(key, value, project_rows, provider, warn_percent)
                        for key, value in sorted(projects.items(), key=lambda pair: -pair[1]["credits"])
                    ],
                    "by_operation": [
                        {"project_id": None, "operation": key, **value}
                        for key, value in sorted(operations.items(), key=lambda pair: -pair[1]["credits"])
                    ],
                }
            )
        return SpendSummary(period=selected.strftime("%Y-%m"), warn_percent=warn_percent, providers=providers)

    async def _locked_row(self, provider: str, period: date) -> ProviderSpend:
        await self._session.execute(
            insert(ProviderSpend)
            .values(
                provider=provider, period_start=period, requests=0, credits=0.0, projects={}, operations={}
            )
            .on_conflict_do_nothing(index_elements=["provider", "period_start"])
        )
        result = await self._session.execute(
            select(ProviderSpend)
            .where(ProviderSpend.provider == provider, ProviderSpend.period_start == period)
            .with_for_update()
        )
        return result.scalar_one()

    async def _projects(self, project_ids: list[str]) -> dict[int, Project]:
        ids: list[int] = []
        for value in project_ids:
            try:
                if int(value) > 0:
                    ids.append(int(value))
            except ValueError:
                continue
        if not ids:
            return {}
        rows = (await self._session.execute(select(Project).where(Project.id.in_(ids)))).scalars().all()
        return {row.id: row for row in rows}

    async def _app_settings(self) -> AppSettings | None:
        result = await self._session.execute(select(AppSettings).order_by(AppSettings.id).limit(1))
        return result.scalar_one_or_none()

    async def _project_limit(self, project_id: int | None, provider: str) -> float | None:
        if not project_id:
            return None
        project = await self._session.get(Project, project_id)
        if project is None:
            return None
        overrides = (project.extra_features or {}).get("spend_limits")
        if not isinstance(overrides, dict):
            return None
        return _limit_value(overrides.get(provider))


class SpendMeter:
    """Protocol implementation opening one short database session per event."""

    def __init__(self, database_url: str, *, project_id: int | None = None) -> None:
        self._database = Database.create(database_url, use_null_pool=True)
        self._project_id = project_id

    async def check(self, provider: str, operation: str, *, projected: float = 0.0) -> None:
        async with self._database.session() as session:
            try:
                await SpendService(session).check(
                    provider,
                    operation,
                    project_id=self._project_id,
                    projected=projected,
                )
            except SpendLimitExceeded:
                await session.commit()
                raise
            await session.commit()

    async def charge(self, provider: str, operation: str, *, credits: float) -> None:
        async with self._database.session() as session:
            await SpendService(session).charge(
                provider,
                operation,
                credits=credits,
                project_id=self._project_id,
            )
            await session.commit()

    async def aclose(self) -> None:
        await self._database.dispose()


def _limits(settings: AppSettings | None) -> dict[str, float]:
    if settings is None:
        return DEFAULT_PROVIDER_SPEND_LIMITS
    raw = settings.provider_spend_limits
    return raw if isinstance(raw, dict) else {}


def _rates(settings: AppSettings | None) -> dict[str, Any] | None:
    return settings.provider_spend_rates if settings is not None else None


def _warn_percent(settings: AppSettings | None) -> int:
    return (
        settings.provider_spend_warn_percent if settings is not None else DEFAULT_PROVIDER_SPEND_WARN_PERCENT
    )


def _limit_value(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _project_credits(projects: Any, project_id: int | None) -> float:
    if not isinstance(projects, dict):
        return 0.0
    item = projects.get(str(project_id or 0))
    if not isinstance(item, dict):
        return 0.0
    try:
        return float(item.get("credits", 0.0))
    except (TypeError, ValueError):
        return 0.0


def _breakdown(raw: Any) -> dict[str, dict[str, float]]:
    result: dict[str, dict[str, float]] = {}
    if not isinstance(raw, dict):
        return result
    for key, item in raw.items():
        if not isinstance(item, dict):
            continue
        result[str(key)] = {
            "requests": int(item.get("requests", 0)),
            "credits": round(float(item.get("credits", 0.0)), 3),
        }
    return result


def validate_period(value: str | None) -> date:
    """Parse a YYYY-MM period and return its first UTC day."""
    if value is None:
        return period_start()
    try:
        year, month = (int(part) for part in value.split("-", 1))
        return date(year, month, 1)
    except (TypeError, ValueError) as error:
        raise ValidationFailed("Период должен быть в формате YYYY-MM") from error


def _project_breakdown(
    key: str,
    value: dict[str, float],
    projects: dict[int, Project],
    provider: str,
    warn_percent: int,
) -> dict[str, Any]:
    project_id: int | None
    try:
        parsed = int(key)
    except ValueError:
        parsed = 0
    project_id = parsed if parsed > 0 else None
    project = projects.get(parsed) if project_id is not None else None
    limit: float | None = None
    if project is not None:
        overrides = (project.extra_features or {}).get("spend_limits")
        if isinstance(overrides, dict):
            limit = _limit_value(overrides.get(provider))
    credits = float(value.get("credits", 0.0))
    percent = round(credits / limit * 100, 1) if limit and limit > 0 else None
    if limit is None:
        state = "unlimited"
    elif credits >= limit:
        state = "blocked"
    elif percent is not None and percent >= warn_percent:
        state = "warning"
    else:
        state = "ok"
    return {
        "project_id": project_id,
        "operation": None,
        "requests": value.get("requests", 0),
        "credits": value.get("credits", 0.0),
        "limit": limit,
        "percent": percent,
        "state": state,
    }
