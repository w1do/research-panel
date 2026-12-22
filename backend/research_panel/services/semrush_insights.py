from __future__ import annotations

import re
from collections.abc import Awaitable, Iterable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any, Literal, NoReturn, TypeVar

from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.core.config import Settings
from research_panel.core.exceptions import (
    DomainError,
    NotFound,
    SpendLimitExceeded,
    UpstreamError,
    ValidationFailed,
)
from research_panel.models.enums import ServiceName
from research_panel.models.project import Project
from research_panel.models.semrush import (
    DomainBacklink,
    DomainMetricMonthly,
    KeywordMetric,
    SemrushInsight,
)
from research_panel.modules.manifest import Capability, get_manifest, normalize_semrush_api_version
from research_panel.providers.base import (
    DomainBacklinksData,
    DomainMetricData,
    KeywordMetricData,
    ProviderError,
    SemrushProviderProtocol,
    SerpResultData,
)
from research_panel.providers.breaker import (
    CooldownActive,
    cooldown_code,
    cooldown_seconds,
)
from research_panel.providers.redaction import redact_text
from research_panel.providers.registry import ConfiguredProviderFactory, ProviderFactory, ProviderSet
from research_panel.repositories.project import ProjectRepository
from research_panel.repositories.query import QueryRepository
from research_panel.repositories.semrush import (
    DomainBacklinkRepository,
    DomainMetricRepository,
    KeywordMetricRepository,
    SemrushInsightRepository,
)
from research_panel.schemas.semrush import (
    DomainBacklinksRead,
    DomainMetricRead,
    DomainOverviewRead,
    KeywordMetricRead,
    KeywordMetricsRead,
    SerpFeaturesRead,
    SerpResultRead,
)
from research_panel.services.analysis import keyword_norm
from research_panel.services.competitor_discovery import normalize_domain
from research_panel.services.regions import resolve_region
from research_panel.services.rules import MAX_QUERIES_PER_PROJECT, MAX_QUERY_LENGTH
from research_panel.services.service_config import ServiceConfig, ServiceConfigService

SEMRUSH_V4_METRICS_BATCH = 100
MAX_DOMAIN_MONTHS = 24
MAX_SERP_LIMIT = 100
DEFAULT_SERP_LIMIT = 10
SERP_INSIGHT_KIND = "serp_results"
MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
PAA_MARKERS = frozenset({"paa", "people_also_ask", "people-also-ask"})
AI_OVERVIEW_MARKERS = frozenset({"ai_overview", "ai-overview"})
T = TypeVar("T")


class SemRushInsightsService:
    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        *,
        provider_factory: ProviderFactory | None = None,
    ) -> None:
        self._session = session
        self._settings = settings
        self._provider_factory = provider_factory
        self._projects = ProjectRepository(session)
        self._queries = QueryRepository(session)
        self._keyword_metrics = KeywordMetricRepository(session)
        self._domain_metrics = DomainMetricRepository(session)
        self._backlinks = DomainBacklinkRepository(session)
        self._insights = SemrushInsightRepository(session)
        self._configs = ServiceConfigService(session, settings)

    async def get_keyword_metrics(
        self,
        project_id: int,
        *,
        query_ids: list[int] | None = None,
        keywords: list[str] | None = None,
        month: str | None = None,
        refresh: bool = False,
        dry_run: bool = False,
    ) -> KeywordMetricsRead:
        project = await self._require_project(project_id)
        await self._require_insights_config()
        effective_month = _month_value(month)
        targets = await self._resolve_metrics_keywords(project, query_ids, keywords)
        batches = _chunks(targets, SEMRUSH_V4_METRICS_BATCH)
        rates = await self._configs.provider_rates(ServiceName.SEMRUSH.value)
        rate = float(rates.get("v4_keyword_metrics", 20.0))
        if dry_run:
            return KeywordMetricsRead(
                requests=len(batches),
                dry_run=True,
                estimated_units=rate * len(batches),
                source="stored",
                total=len(targets),
            )
        ttl = self._settings.provider_cache_ttl_seconds
        existing = await self._keyword_metrics.list_by_project(
            project.id,
            keyword_norms=[keyword_norm(value) for value in targets],
            month=effective_month,
        )
        known: dict[str, KeywordMetric] = {}
        for row in existing:
            if refresh or not _is_fresh(row.fetched_at, ttl):
                continue
            known[row.keyword_norm] = row
        to_fetch = [value for value in targets if keyword_norm(value) not in known]
        requests = 0
        warnings: list[str] = []
        fetched_any = False
        fetched_at: datetime | None = _latest_fetched(known.values())
        if to_fetch:
            region = resolve_region(project.region, project.city)
            providers, owned = await self._open_providers(project.id)
            try:
                await self._raise_if_paused(providers)
                provider = self._insights_provider(providers)
                if provider is None:
                    raise ValidationFailed(
                        "Модуль SemRush не включён или не настроен",
                        code="module_not_available",
                        details={"module": ServiceName.SEMRUSH.value},
                    )
                errors: list[BaseException] = []
                for batch in _chunks(to_fetch, SEMRUSH_V4_METRICS_BATCH):
                    requests += 1
                    rows, error = await self._invoke(
                        providers,
                        provider.keyword_metrics(
                            batch,
                            database=region.semrush_database,
                            month=effective_month,
                            device=project.device.value,
                        ),
                    )
                    if error is not None:
                        errors.append(error)
                        if cooldown_seconds(error) is not None:
                            break
                        continue
                    fetched_any = True
                    now = datetime.now(tz=UTC)
                    for item in rows or []:
                        row = _keyword_metric_row(project.id, item, effective_month, now)
                        known[row.keyword_norm] = row
                        await self._keyword_metrics.upsert(row)
                    fetched_at = max(fetched_at, now) if fetched_at is not None else now
                if errors and not known and not fetched_any:
                    await self._raise_upstream(errors[0])
                for error in errors:
                    warnings.append(_error_message(error))
                if fetched_any:
                    await self._session.commit()
            finally:
                if owned:
                    await providers.aclose()
        items: list[KeywordMetricRead] = []
        missing: list[str] = []
        for value in targets:
            found = known.get(keyword_norm(value))
            if found is None:
                missing.append(value)
            else:
                items.append(_keyword_metric_read(found))
        return KeywordMetricsRead(
            items=items,
            missing=missing,
            requests=requests,
            dry_run=False,
            estimated_units=rate * requests,
            fetched_at=fetched_at,
            source="semrush" if fetched_any else "stored",
            warnings=warnings,
            total=len(targets),
        )

    async def get_domain_overview(
        self,
        project_id: int,
        *,
        domain: str | None = None,
        months: int = 12,
        refresh: bool = False,
    ) -> DomainOverviewRead:
        project = await self._require_project(project_id)
        await self._require_insights_config()
        if months < 1 or months > MAX_DOMAIN_MONTHS:
            message = f"months должен быть от 1 до {MAX_DOMAIN_MONTHS}"
            raise ValidationFailed(message)
        resolved = _resolve_domain(project, domain)
        months_list = _last_months(months, datetime.now(tz=UTC))
        ttl = self._settings.provider_cache_ttl_seconds
        stored = {
            row.month: row
            for row in await self._domain_metrics.list_by_domain(
                project.id,
                resolved,
                months=months_list,
            )
        }
        fresh = {
            month: row for month, row in stored.items() if not refresh and _is_fresh(row.fetched_at, ttl)
        }
        to_fetch = [month for month in months_list if month not in fresh]
        warnings: list[str] = []
        fetched_any = False
        if to_fetch:
            providers, owned = await self._open_providers(project.id)
            try:
                await self._raise_if_paused(providers)
                provider = self._insights_provider(providers)
                if provider is None:
                    raise ValidationFailed(
                        "Модуль SemRush не включён или не настроен",
                        code="module_not_available",
                        details={"module": ServiceName.SEMRUSH.value},
                    )
                region = resolve_region(project.region, project.city)
                current_month = months_list[-1]
                summary_error: BaseException | None = None
                trend_error: BaseException | None = None
                if current_month in to_fetch:
                    summary, summary_error = await self._invoke(
                        providers,
                        provider.domain_summary(
                            resolved,
                            database=region.semrush_database,
                            month=current_month,
                            device=project.device.value,
                        ),
                    )
                    if summary_error is None:
                        fetched_any = True
                        if summary is not None:
                            row = _domain_metric_row(project.id, resolved, summary, current_month)
                            await self._domain_metrics.upsert(row)
                            stored[row.month] = row
                history_missing = [month for month in to_fetch if month != current_month]
                if history_missing:
                    points, trend_error = await self._invoke(
                        providers,
                        provider.domain_trend(
                            resolved,
                            database=region.semrush_database,
                            date_from=min(history_missing),
                            date_to=max(history_missing),
                            device=project.device.value,
                        ),
                    )
                    if trend_error is None:
                        fetched_any = True
                        now = datetime.now(tz=UTC)
                        for point in points or []:
                            if point.month not in months_list:
                                continue
                            row = _domain_metric_row(project.id, resolved, point, point.month, now)
                            await self._domain_metrics.upsert(row)
                            stored[row.month] = row
                if summary_error is not None and trend_error is not None:
                    await self._raise_upstream(summary_error)
                if summary_error is not None and not history_missing:
                    await self._raise_upstream(summary_error)
                if summary_error is not None:
                    warnings.append(f"Сводка домена недоступна: {_error_message(summary_error)}")
                if trend_error is not None:
                    warnings.append(f"История домена недоступна: {_error_message(trend_error)}")
                if fetched_any:
                    await self._session.commit()
            finally:
                if owned:
                    await providers.aclose()
        history = [_domain_metric_read(stored[month], month) for month in months_list if month in stored]
        latest = history[-1] if history else None
        fetched_at = _latest_fetched(stored.values())
        return DomainOverviewRead(
            domain=resolved,
            latest=latest,
            history=history,
            fetched_at=fetched_at,
            source="semrush" if fetched_any else "stored",
            warnings=warnings,
        )

    async def get_domain_backlinks(
        self,
        project_id: int,
        *,
        domain: str | None = None,
        refresh: bool = False,
        providers: ProviderSet | None = None,
    ) -> DomainBacklinksRead:
        project = await self._require_project(project_id)
        await self._require_insights_config()
        resolved = _resolve_domain(project, domain)
        ttl = self._settings.provider_cache_ttl_seconds
        row = await self._backlinks.get(project.id, resolved)
        if row is not None and not refresh and _is_fresh(row.fetched_at, ttl):
            return _backlinks_read(resolved, row, source="stored")
        provider_set, owned = await self._open_providers(project.id, providers)
        try:
            await self._raise_if_paused(provider_set)
            provider = self._insights_provider(provider_set)
            if provider is None:
                raise ValidationFailed(
                    "Модуль SemRush не включён или не настроен",
                    code="module_not_available",
                    details={"module": ServiceName.SEMRUSH.value},
                )
            data, error = await self._invoke(provider_set, provider.domain_backlinks(resolved))
            if error is not None:
                await self._raise_upstream(error)
            now = datetime.now(tz=UTC)
            row = _backlinks_row(project.id, resolved, data or DomainBacklinksData(), now)
            await self._backlinks.upsert(row)
            await self._session.commit()
            return _backlinks_read(resolved, row, source="semrush")
        finally:
            if owned:
                await provider_set.aclose()

    async def get_serp_features(
        self,
        project_id: int,
        *,
        keyword: str | None = None,
        limit: int = DEFAULT_SERP_LIMIT,
        month: str | None = None,
        refresh: bool = False,
    ) -> SerpFeaturesRead:
        project = await self._require_project(project_id)
        await self._require_insights_config()
        if limit < 1 or limit > MAX_SERP_LIMIT:
            message = f"limit должен быть от 1 до {MAX_SERP_LIMIT}"
            raise ValidationFailed(message)
        resolved_keyword = _resolve_keyword(project, keyword)
        effective_month = _month_value(month)
        subject = keyword_norm(resolved_keyword)
        ttl = self._settings.provider_cache_ttl_seconds
        row = await self._insights.get(project.id, SERP_INSIGHT_KIND, subject)
        if (
            row is not None
            and not refresh
            and _is_fresh(row.fetched_at, ttl)
            and _cached_serp_usable(row.payload, effective_month, limit)
        ):
            return _serp_features_read(row, resolved_keyword, limit, source="stored")
        providers, owned = await self._open_providers(project.id)
        try:
            await self._raise_if_paused(providers)
            provider = self._insights_provider(providers)
            if provider is None:
                raise ValidationFailed(
                    "Модуль SemRush не включён или не настроен",
                    code="module_not_available",
                    details={"module": ServiceName.SEMRUSH.value},
                )
            region = resolve_region(project.region, project.city)
            results, error = await self._invoke(
                providers,
                provider.serp_results(
                    resolved_keyword,
                    database=region.semrush_database,
                    limit=limit,
                    month=effective_month,
                    device=project.device.value,
                ),
            )
            if error is not None:
                await self._raise_upstream(error)
            points = results or []
            paa_present, ai_present = _serp_flags(points)
            now = datetime.now(tz=UTC)
            payload: dict[str, Any] = {
                "keyword": resolved_keyword,
                "month": effective_month,
                "limit": limit,
                "results": [_serp_result_payload(item) for item in points],
                "paa_present": paa_present,
                "ai_overview_present": ai_present,
            }
            row = SemrushInsight(
                project_id=project.id,
                kind=SERP_INSIGHT_KIND,
                subject=subject,
                payload=payload,
                fetched_at=now,
            )
            row = await self._insights.upsert(row)
            await self._session.commit()
            return _serp_features_read(row, resolved_keyword, limit, source="semrush")
        finally:
            if owned:
                await providers.aclose()

    async def _resolve_metrics_keywords(
        self,
        project: Project,
        query_ids: list[int] | None,
        keywords: list[str] | None,
    ) -> list[str]:
        chosen: list[str] = []
        if keywords:
            chosen.extend(keywords)
        if query_ids is not None:
            if not query_ids:
                message = "Список query_ids пуст"
                raise ValidationFailed(message)
            rows = {query.id: query for query in await self._queries.list_by_project(project.id)}
            for query_id in _unique_ints(query_ids):
                query = rows.get(query_id)
                if query is None:
                    message = f"Запрос {query_id} не найден в проекте"
                    raise ValidationFailed(message)
                chosen.append(query.text)
        if not keywords and query_ids is None:
            queries = sorted(project.queries, key=lambda item: (item.position, item.id))
            chosen = [query.text for query in queries[:MAX_QUERIES_PER_PROJECT]]
        targets = _normalize_keywords(chosen)
        if not targets:
            message = "Нет ключевых запросов для метрик"
            raise ValidationFailed(message)
        if len(targets) > MAX_QUERIES_PER_PROJECT:
            message = f"Не более {MAX_QUERIES_PER_PROJECT} ключей за запрос"
            raise ValidationFailed(message)
        return targets

    async def _require_project(self, project_id: int) -> Project:
        project = await self._projects.get(project_id)
        if project is None:
            message = "Проект не найден"
            raise NotFound(message)
        return project

    async def _require_insights_config(self) -> ServiceConfig:
        config = await self._configs.get(ServiceName.SEMRUSH)
        manifest = get_manifest(ServiceName.SEMRUSH)
        version = normalize_semrush_api_version(config.api_version)
        available = (
            manifest is not None
            and Capability.INSIGHTS in manifest.capabilities
            and config.enabled
            and config.configured
            and version != "v3"
            and bool(config.api_key_v4)
        )
        if not available:
            message = "Модуль SemRush не включён или не настроен для инсайтов"
            raise ValidationFailed(
                message,
                code="module_not_available",
                details={"module": ServiceName.SEMRUSH.value},
            )
        return config

    async def _open_providers(
        self,
        project_id: int,
        providers: ProviderSet | None = None,
    ) -> tuple[ProviderSet, bool]:
        if providers is not None:
            return providers, False
        factory = self._provider_factory or ConfiguredProviderFactory(self._configs, self._settings)
        provider_set = await factory.build(use_cache=True, project_id=project_id)
        configs = await self._configs.all()
        provider_set.restrict({service for service, config in configs.items() if config.enabled})
        return provider_set, True

    def _insights_provider(self, providers: ProviderSet) -> SemrushProviderProtocol | None:
        for manifest, provider in providers.for_capability(Capability.INSIGHTS):
            if manifest.id is ServiceName.SEMRUSH and isinstance(provider, SemrushProviderProtocol):
                return provider
        return None

    async def _raise_if_paused(self, providers: ProviderSet) -> None:
        cooldown = providers.cooldown
        if cooldown is None:
            return
        state = await cooldown.active(ServiceName.SEMRUSH.value)
        if state is None:
            return
        message = f"semrush: источник на паузе после ошибки ({state.message})"
        raise UpstreamError(
            message,
            details={"provider": ServiceName.SEMRUSH.value, "code": "cooldown"},
        )

    async def _invoke(
        self,
        providers: ProviderSet,
        awaitable: Awaitable[T],
    ) -> tuple[T | None, BaseException | None]:
        try:
            return await awaitable, None
        except (ProviderError, SpendLimitExceeded, CooldownActive) as error:
            await self._trip_cooldown(providers, error)
            return None, error

    async def _trip_cooldown(self, providers: ProviderSet, error: BaseException) -> None:
        cooldown = providers.cooldown
        if cooldown is None:
            return
        seconds = cooldown_seconds(error)
        if seconds is None:
            return
        await cooldown.trip(
            ServiceName.SEMRUSH.value,
            cooldown_code(error),
            _error_message(error),
            ttl=seconds,
        )

    async def _raise_upstream(self, error: BaseException) -> NoReturn:
        if isinstance(error, SpendLimitExceeded):
            code = "spend_limit"
        elif isinstance(error, CooldownActive):
            code = "cooldown"
        elif isinstance(error, ProviderError):
            code = error.kind.value
        elif isinstance(error, DomainError):
            code = error.code
        else:
            code = "unavailable"
        message = _error_message(error)
        config = await self._configs.get(ServiceName.SEMRUSH)
        if config.api_key_v4:
            message = message.replace(config.api_key_v4, "***")
        raise UpstreamError(
            redact_text(message),
            details={"provider": ServiceName.SEMRUSH.value, "code": code},
        ) from error


def keyword_metrics_payload(rows: Sequence[KeywordMetric]) -> dict[str, dict[str, Any]]:
    latest: dict[str, KeywordMetric] = {}
    for row in rows:
        current = latest.get(row.keyword_norm)
        if current is None or (row.month, row.fetched_at) >= (current.month, current.fetched_at):
            latest[row.keyword_norm] = row
    return {
        norm: {
            "keyword": row.keyword,
            "search_volume": row.search_volume,
            "cpc": row.cpc,
            "keyword_difficulty": row.keyword_difficulty,
            "competitive_density": row.competitive_density,
            "intents": list(row.intents or []),
            "trends": list(row.trends or []),
            "serp_features": list(row.serp_features or []),
        }
        for norm, row in latest.items()
    }


async def attach_competitor_context(
    session: AsyncSession,
    project_id: int,
    entries: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    copies = [dict(entry) for entry in entries]
    domains = [str(entry.get("domain") or "") for entry in copies]
    domains = [domain for domain in domains if domain]
    if not domains:
        return copies
    backlinks = {
        row.domain: row
        for row in await DomainBacklinkRepository(session).list_by_domains(project_id, domains)
    }
    metrics = await DomainMetricRepository(session).latest_by_domains(project_id, domains)
    for entry in copies:
        domain = str(entry.get("domain") or "")
        links = backlinks.get(domain)
        if links is not None:
            if links.score is not None:
                entry["backlinks_score"] = links.score
            if links.backlinks_count is not None:
                entry["backlinks_count"] = links.backlinks_count
            if links.domains_count is not None:
                entry["backlinks_domains"] = links.domains_count
        metric = metrics.get(domain)
        if metric is not None:
            if metric.rank is not None:
                entry["domain_rank"] = metric.rank
            if metric.organic_traffic is not None:
                entry["organic_traffic"] = metric.organic_traffic
    return copies


def _resolve_domain(project: Project, value: str | None) -> str:
    raw = value if value is not None else project.site_domain
    if raw is None:
        raw = project.site_domain
    if raw is None or not str(raw).strip():
        message = "Домен не задан: укажите домен или site_url проекта"
        raise ValidationFailed(message)
    domain = normalize_domain(str(raw))
    if not domain or "." not in domain:
        message = "Некорректный домен"
        raise ValidationFailed(message)
    return domain


def _resolve_keyword(project: Project, value: str | None) -> str:
    if value is not None and value.strip():
        keyword = " ".join(value.split())
    else:
        queries = sorted(project.queries, key=lambda item: (item.position, item.id))
        main = next((query for query in queries if query.is_main), None)
        if main is None and project.main_query_id is not None:
            main = next((query for query in queries if query.id == project.main_query_id), None)
        if main is None and queries:
            main = queries[0]
        if main is None:
            message = "У проекта нет главного запроса"
            raise ValidationFailed(message)
        keyword = main.text.strip()
    if not keyword:
        message = "Укажите ключевую фразу"
        raise ValidationFailed(message)
    if len(keyword) > MAX_QUERY_LENGTH:
        message = f"Ключевая фраза длиннее {MAX_QUERY_LENGTH} символов"
        raise ValidationFailed(message)
    return keyword


def _normalize_keywords(values: Sequence[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        text = " ".join(str(value).split())
        if not text:
            continue
        if len(text) > MAX_QUERY_LENGTH:
            message = f"Ключевая фраза длиннее {MAX_QUERY_LENGTH} символов"
            raise ValidationFailed(message)
        key = keyword_norm(text)
        if key in seen:
            continue
        seen.add(key)
        result.append(text)
    return result


def _unique_ints(values: Sequence[int]) -> list[int]:
    seen: set[int] = set()
    result: list[int] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _chunks(values: Sequence[str], size: int) -> list[list[str]]:
    return [list(values[index : index + size]) for index in range(0, len(values), size)]


def _month_value(month: str | None) -> str:
    if month is None:
        return datetime.now(tz=UTC).strftime("%Y-%m")
    text = month.strip()
    if not MONTH_RE.match(text):
        message = "Месяц должен быть в формате YYYY-MM"
        raise ValidationFailed(message)
    return text


def _last_months(count: int, now: datetime) -> list[str]:
    year = now.year
    month = now.month
    values: list[str] = []
    for _ in range(count):
        values.append(f"{year:04d}-{month:02d}")
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    values.reverse()
    return values


def _is_fresh(fetched_at: datetime | None, ttl: int) -> bool:
    if fetched_at is None:
        return False
    moment = fetched_at if fetched_at.tzinfo is not None else fetched_at.replace(tzinfo=UTC)
    return (datetime.now(tz=UTC) - moment).total_seconds() < max(ttl, 0)


def _latest_fetched(rows: Iterable[Any]) -> datetime | None:
    values = [row.fetched_at for row in rows if getattr(row, "fetched_at", None) is not None]
    return max(values) if values else None


def _keyword_metric_row(
    project_id: int,
    data: KeywordMetricData,
    month: str,
    fetched_at: datetime,
) -> KeywordMetric:
    return KeywordMetric(
        project_id=project_id,
        keyword=data.keyword,
        keyword_norm=keyword_norm(data.keyword),
        month=data.month or month,
        search_volume=data.search_volume,
        cpc=data.cpc,
        keyword_difficulty=data.keyword_difficulty,
        competitive_density=data.competitive_density,
        intents=list(data.intents),
        trends=list(data.trends),
        serp_features=list(data.serp_features),
        source=ServiceName.SEMRUSH.value,
        fetched_at=fetched_at,
    )


def _keyword_metric_read(row: KeywordMetric) -> KeywordMetricRead:
    return KeywordMetricRead(
        keyword=row.keyword,
        month=row.month,
        search_volume=row.search_volume,
        cpc=row.cpc,
        keyword_difficulty=row.keyword_difficulty,
        competitive_density=row.competitive_density,
        intents=list(row.intents or []),
        trends=list(row.trends or []),
        serp_features=list(row.serp_features or []),
    )


def _domain_metric_row(
    project_id: int,
    domain: str,
    data: DomainMetricData,
    month: str,
    fetched_at: datetime | None = None,
) -> DomainMetricMonthly:
    return DomainMetricMonthly(
        project_id=project_id,
        domain=domain,
        month=data.month or month,
        rank=data.rank,
        organic_positions=data.organic_positions,
        organic_traffic=data.organic_traffic,
        positions_top3=data.positions_top3,
        positions_top4_10=data.positions_top4_10,
        positions_top11_20=data.positions_top11_20,
        new_keywords=data.new_keywords,
        lost_keywords=data.lost_keywords,
        branded_traffic=data.branded_traffic,
        fetched_at=fetched_at or datetime.now(tz=UTC),
    )


def _domain_metric_read(row: DomainMetricMonthly, month: str) -> DomainMetricRead:
    return DomainMetricRead(
        month=row.month or month,
        rank=row.rank,
        organic_positions=row.organic_positions,
        organic_traffic=row.organic_traffic,
        positions_top3=row.positions_top3,
        positions_top4_10=row.positions_top4_10,
        positions_top11_20=row.positions_top11_20,
        new_keywords=row.new_keywords,
        lost_keywords=row.lost_keywords,
        branded_traffic=row.branded_traffic,
    )


def _backlinks_row(
    project_id: int,
    domain: str,
    data: DomainBacklinksData,
    fetched_at: datetime,
) -> DomainBacklink:
    return DomainBacklink(
        project_id=project_id,
        domain=domain,
        score=data.score,
        backlinks_count=data.backlinks_count,
        domains_count=data.domains_count,
        follows=data.follows,
        nofollows=data.nofollows,
        new_backlinks=data.new_backlinks,
        lost_backlinks=data.lost_backlinks,
        fetched_at=fetched_at,
    )


def _backlinks_read(
    domain: str,
    row: DomainBacklink,
    *,
    source: Literal["semrush", "stored"],
) -> DomainBacklinksRead:
    return DomainBacklinksRead(
        domain=domain,
        score=row.score,
        backlinks_count=row.backlinks_count,
        domains_count=row.domains_count,
        follows=row.follows,
        nofollows=row.nofollows,
        new_backlinks=row.new_backlinks,
        lost_backlinks=row.lost_backlinks,
        fetched_at=row.fetched_at,
        source=source,
    )


def _serp_result_payload(item: SerpResultData) -> dict[str, Any]:
    return {
        "position": item.position,
        "domain": item.domain,
        "url": item.url,
        "traffic": item.traffic,
        "keyword_serp_features": list(item.keyword_serp_features),
        "serp_feature": item.serp_feature,
    }


def _serp_flags(points: Sequence[SerpResultData]) -> tuple[bool, bool]:
    features: set[str] = set()
    for item in points:
        features.update(item.keyword_serp_features)
        if item.serp_feature:
            features.add(item.serp_feature)
    return bool(features & PAA_MARKERS), bool(features & AI_OVERVIEW_MARKERS)


def _cached_serp_usable(payload: Any, month: str, limit: int) -> bool:
    if not isinstance(payload, Mapping):
        return False
    if payload.get("month") != month:
        return False
    cached_limit = payload.get("limit")
    if not isinstance(cached_limit, int):
        return False
    return cached_limit >= limit and isinstance(payload.get("results"), list)


def _serp_features_read(
    row: SemrushInsight,
    keyword: str,
    limit: int,
    *,
    source: Literal["semrush", "stored"],
) -> SerpFeaturesRead:
    payload = row.payload if isinstance(row.payload, Mapping) else {}
    raw_results = payload.get("results")
    results: list[SerpResultRead] = []
    if isinstance(raw_results, list):
        for item in raw_results[:limit]:
            if not isinstance(item, Mapping):
                continue
            results.append(
                SerpResultRead(
                    position=int(item.get("position") or 0),
                    domain=str(item.get("domain") or ""),
                    url=_optional_str(item.get("url")),
                    traffic=_optional_int(item.get("traffic")),
                    keyword_serp_features=_string_list(item.get("keyword_serp_features")),
                    serp_feature=_optional_str(item.get("serp_feature")),
                )
            )
    paa_present = bool(payload.get("paa_present", False))
    ai_overview_present = bool(payload.get("ai_overview_present", False))
    return SerpFeaturesRead(
        keyword=str(payload.get("keyword") or keyword),
        month=_optional_str(payload.get("month")),
        results=results,
        paa_present=paa_present,
        ai_overview_present=ai_overview_present,
        fetched_at=row.fetched_at,
        source=source,
    )


def _error_message(error: BaseException) -> str:
    return str(getattr(error, "message", None) or str(error))[:300]


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _optional_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    result: list[str] = []
    for item in value:
        text = _optional_str(item)
        if text is not None:
            result.append(text)
    return result
