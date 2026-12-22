"""Content brief generation from the deterministic run analysis."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Mapping
from typing import Any, cast

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.core.config import Settings
from research_panel.core.exceptions import Conflict, DomainError, NotFound, ValidationFailed
from research_panel.core.logging import get_logger
from research_panel.models.content_brief import ContentBrief
from research_panel.models.enums import Actor, ContentBriefStatus, ServiceName
from research_panel.models.project import Project
from research_panel.providers.base import LlmClientProtocol, ProviderError
from research_panel.providers.llm import DEFAULT_MODEL, MAX_ATTEMPTS, RETRY_BUDGET
from research_panel.providers.registry import build_llm_provider
from research_panel.repositories.content_brief import ContentBriefRepository
from research_panel.repositories.project import ProjectRepository
from research_panel.repositories.run import RunRepository
from research_panel.repositories.snapshot import SnapshotRepository
from research_panel.schemas.analysis import AnalysisCluster, PageType, RunAnalysis
from research_panel.schemas.brief import BriefPayload, ContentBriefCreate, ContentBriefRead
from research_panel.services.audit import AuditService
from research_panel.services.dispatch_protocol import RunDispatcher
from research_panel.services.recommendation import (
    build_repair_prompt,
    format_provider_error,
    provider_error_code,
)
from research_panel.services.run import RunService
from research_panel.services.semrush_insights import attach_competitor_context, load_url_keywords
from research_panel.services.service_config import ServiceConfigService

MAX_PROMPT_CHARS = 24000
CLUSTER_KEYWORDS_LIMIT = 40
TOP_LIMIT = 10
COMPETITORS_LIMIT = 10
SNIPPET_LIMIT = 200
UNKNOWN_KEYWORD_SHARE = 0.2
logger = get_logger(__name__)


class BriefService:
    """Creates and generates content briefs stored separately from recommendations."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings,
        *,
        dispatcher: RunDispatcher | None = None,
    ) -> None:
        self._session = session
        self._settings = settings
        self._dispatcher = dispatcher
        self._runs = RunRepository(session)
        self._projects = ProjectRepository(session)
        self._snapshots = SnapshotRepository(session)
        self._briefs = ContentBriefRepository(session)
        self._configs = ServiceConfigService(session, settings)
        self._audit = AuditService(session)

    async def start(
        self,
        run_id: int,
        payload: ContentBriefCreate,
        *,
        actor: Actor,
    ) -> ContentBriefRead:
        """Create a pending brief and queue its generation."""
        run = await self._runs.get(run_id)
        if run is None:
            message = "Прогон не найден"
            raise NotFound(message)
        project = await self._projects.get(run.project_id)
        if project is None:
            message = "Проект не найден"
            raise NotFound(message)
        snapshot = await self._snapshots.get_by_run(run_id)
        if snapshot is None:
            message = "Снимок прогона не найден"
            raise Conflict(message, code="snapshot_not_found")
        analysis: RunAnalysis | None = None
        if payload.cluster_id is not None:
            analysis = await RunService(self._session, self._settings).get_analysis(run_id)
            _select_cluster(analysis, payload.cluster_id, None)
        config = await self._configs.get(ServiceName.LLM)
        if not config.configured or config.api_key is None:
            message = "LLM не настроен — добавьте ключ OpenCode Go в настройках"
            raise ValidationFailed(message, code="llm_not_configured")
        if analysis is None:
            analysis = await RunService(self._session, self._settings).get_analysis(run_id)
        keyword = (payload.keyword or "").strip() or None
        cluster = _select_cluster(analysis, payload.cluster_id, keyword)
        target_keyword = keyword or (cluster.main_keyword if cluster is not None else "")
        if not target_keyword:
            message = "Укажите cluster_id или keyword: в анализе нет кластеров"
            raise ValidationFailed(message)
        page_type = payload.page_type or (cluster.page_type if cluster is not None else "article")
        raw_data = dict(snapshot.data or {})
        competitor_entries = raw_data.get("competitors")
        if isinstance(competitor_entries, list):
            raw_data["competitors"] = await attach_competitor_context(
                self._session,
                project.id,
                [item for item in competitor_entries if isinstance(item, dict)],
            )
        url_keywords = (
            await load_url_keywords(self._session, project.id, payload.target_url)
            if payload.target_url
            else []
        )
        prompt = build_brief_prompt(
            project,
            analysis,
            cluster,
            target_keyword,
            page_type,
            raw_data,
            target_url=payload.target_url,
            url_keywords=url_keywords,
        )
        brief = ContentBrief(
            run_id=run.id,
            project_id=project.id,
            cluster_id=cluster.id if cluster is not None else None,
            target_keyword=target_keyword,
            page_type=page_type,
            model=payload.model or config.model or DEFAULT_MODEL,
            status=ContentBriefStatus.PENDING,
            prompt=prompt,
            payload={},
        )
        await self._briefs.create(brief)
        await self._audit.record(
            actor=actor,
            action="brief.create",
            entity="content_brief",
            entity_id=brief.id,
            payload={"cluster_id": brief.cluster_id, "page_type": brief.page_type},
        )
        await self._session.commit()
        await self._session.refresh(brief)
        if self._dispatcher is not None:
            await self._dispatcher.dispatch_brief(brief.id)
        return _to_read(brief)

    async def generate(self, brief_id: int, *, llm: LlmClientProtocol | None = None) -> ContentBriefRead:
        """Generate a brief with the configured or injected LLM."""
        brief = await self._briefs.get(brief_id)
        if brief is None:
            message = "Бриф не найден"
            raise NotFound(message)
        client = llm
        owned_client: LlmClientProtocol | None = None
        if client is None:
            config = await self._configs.get(ServiceName.LLM)
            client = build_llm_provider(config, model=brief.model)
            if client is None:
                brief.status = ContentBriefStatus.ERROR
                brief.error = "LLM не настроен — добавьте ключ OpenCode Go в настройках"
                brief.error_code = "not_configured"
                await self._session.commit()
                return _to_read(brief)
            owned_client = client
        snapshot = await self._snapshots.get_by_run(brief.run_id)
        data = snapshot.data if snapshot is not None else {}
        analysis = await RunService(self._session, self._settings).get_analysis(brief.run_id)
        keyword_map = {item.keyword.casefold(): item for item in analysis.keywords}
        cluster = _select_cluster(analysis, brief.cluster_id, brief.target_keyword)
        cluster_keywords = _cluster_keywords(analysis, cluster, brief.target_keyword, keyword_map)
        nearest = _nearest_keywords(
            analysis,
            brief.target_keyword,
            known={item.keyword for item in cluster_keywords},
        )
        opportunities = _cluster_opportunities(analysis, cluster, brief.target_keyword)
        allowed_keywords = {
            brief.target_keyword.casefold(),
            *(item.keyword.casefold() for item in cluster_keywords),
            *(item.keyword.casefold() for item in nearest),
            *(str(item.keyword).casefold() for item in opportunities),
        }
        own_domain = _own_domain(data) or analysis.own_domain
        allowed_domains = _allowed_competitor_domains(data)
        allowed_domains |= {domain.casefold() for domain in analysis.competitors if domain != own_domain}
        try:
            await self._generate(brief, client, allowed_keywords, allowed_domains)
        finally:
            if owned_client is not None:
                closer = getattr(owned_client, "aclose", None)
                if callable(closer):
                    await closer()
        return _to_read(brief)

    async def _generate(
        self,
        brief: ContentBrief,
        client: LlmClientProtocol,
        allowed_keywords: set[str],
        allowed_domains: set[str],
    ) -> None:
        raw: dict[str, Any] = {}
        payload: BriefPayload | None = None
        validation_error: str | None = None
        deadline = time.monotonic() + RETRY_BUDGET
        for attempt in range(1, MAX_ATTEMPTS + 1):
            request_prompt = (
                brief.prompt if attempt == 1 else build_repair_prompt(brief.prompt, raw, validation_error)
            )
            try:
                raw = await client.complete(request_prompt, model=brief.model)
            except DomainError as error:
                brief.status = ContentBriefStatus.ERROR
                brief.error = error.message
                brief.error_code = error.code
                brief.payload = {"raw": _raw_text(raw)}
                await self._session.commit()
                return
            except ProviderError as error:
                brief.status = ContentBriefStatus.ERROR
                brief.error = format_provider_error(error)
                brief.error_code = provider_error_code(error)
                brief.payload = {"raw": _raw_text(raw)}
                await self._session.commit()
                return
            payload, validation_error = _validate(raw)
            if payload is not None:
                break
            logger.warning(
                "brief attempt %s/%s failed: kind=validation",
                attempt,
                MAX_ATTEMPTS,
            )
            if attempt >= MAX_ATTEMPTS or time.monotonic() >= deadline:
                break
        if payload is None:
            brief.status = ContentBriefStatus.ERROR
            brief.error = f"invalid_response: {validation_error}"
            brief.error_code = "invalid_response"
            brief.payload = {"raw": _raw_text(raw)}
            await self._session.commit()
            return
        payload = _postprocess_payload(payload, allowed_keywords, allowed_domains, brief.id)
        brief.status = ContentBriefStatus.SUCCESS
        brief.payload = payload.model_dump()
        brief.error = None
        brief.error_code = None
        await self._session.commit()

    async def get(self, brief_id: int) -> ContentBriefRead:
        brief = await self._briefs.get(brief_id)
        if brief is None:
            message = "Бриф не найден"
            raise NotFound(message)
        return _to_read(brief)

    async def list_by_run(self, run_id: int) -> list[ContentBriefRead]:
        if await self._runs.get(run_id) is None:
            message = "Прогон не найден"
            raise NotFound(message)
        return [_to_read(brief) for brief in await self._briefs.list_by_run(run_id)]


def _allowed_competitor_domains(data: Mapping[str, Any]) -> set[str]:
    own = data.get("own")
    own_domain = str(own.get("domain")) if isinstance(own, Mapping) and own.get("domain") else None
    domains: set[str] = set()
    for entry in data.get("competitors") or []:
        domain = str(entry.get("domain") or "")
        if domain and domain != own_domain:
            domains.add(domain.casefold())
    for item in (data.get("serp") or {}).get("organic") or []:
        domain = str(item.get("domain") or "")
        if domain and domain != own_domain:
            domains.add(domain.casefold())
    return domains


def _postprocess_payload(
    payload: BriefPayload,
    allowed_keywords: set[str],
    allowed_domains: set[str],
    brief_id: int,
) -> BriefPayload:
    competitors = [item for item in payload.competitor_analysis if item.domain.casefold() in allowed_domains]
    if len(competitors) != len(payload.competitor_analysis):
        logger.warning(
            "brief %s: removed %s competitor domains absent from prompt input",
            brief_id,
            len(payload.competitor_analysis) - len(competitors),
        )
    total = sum(len(item.keywords_to_use) for item in payload.outline)
    unknown = [
        keyword
        for item in payload.outline
        for keyword in item.keywords_to_use
        if keyword.casefold() not in allowed_keywords
    ]
    max_unknown = int(total * UNKNOWN_KEYWORD_SHARE)
    if len(unknown) > max_unknown:
        logger.warning(
            "brief %s: %s of %s keywords_to_use are not in prompt input; capped at 20%%",
            brief_id,
            len(unknown),
            total,
        )
    remaining = max_unknown
    outline = []
    for item in payload.outline:
        kept: list[str] = []
        for keyword in item.keywords_to_use:
            if keyword.casefold() in allowed_keywords or remaining > 0:
                kept.append(keyword)
                if keyword.casefold() not in allowed_keywords:
                    remaining -= 1
        outline.append(item.model_copy(update={"keywords_to_use": kept}))
    return payload.model_copy(update={"competitor_analysis": competitors, "outline": outline})


def _select_cluster(
    analysis: RunAnalysis,
    cluster_id: str | None,
    keyword: str | None,
) -> AnalysisCluster | None:
    if cluster_id is not None:
        for cluster in analysis.clusters:
            if cluster.id == cluster_id:
                return cluster
        message = f"Кластер {cluster_id} не найден"
        raise NotFound(message)
    if keyword is not None:
        for cluster in analysis.clusters:
            if any(item.keyword == keyword for item in cluster.keywords):
                return cluster
        return None
    if analysis.clusters:
        return analysis.clusters[0]
    return None


def _validate(raw: dict[str, Any]) -> tuple[BriefPayload | None, str | None]:
    try:
        return BriefPayload.model_validate(raw), None
    except ValidationError as error:
        return None, str(error)


def _raw_text(raw: dict[str, Any]) -> str:
    return json.dumps(raw, ensure_ascii=False)[:4000]


def _to_read(brief: ContentBrief) -> ContentBriefRead:
    payload: BriefPayload | None = None
    if brief.status is ContentBriefStatus.SUCCESS and brief.payload:
        try:
            payload = BriefPayload.model_validate(brief.payload)
        except ValidationError:
            payload = None
    return ContentBriefRead(
        id=brief.id,
        run_id=brief.run_id,
        project_id=brief.project_id,
        cluster_id=brief.cluster_id,
        target_keyword=brief.target_keyword,
        page_type=cast(PageType, brief.page_type),
        model=brief.model,
        status=brief.status.value,
        error=brief.error,
        error_code=brief.error_code,
        payload=payload,
        created_at=brief.created_at,
    )


def build_brief_prompt(
    project: Project,
    analysis: RunAnalysis,
    cluster: AnalysisCluster | None,
    target_keyword: str,
    page_type: str,
    data: Mapping[str, Any],
    *,
    target_url: str | None = None,
    url_keywords: list[dict[str, Any]] | None = None,
) -> str:
    """Build a bounded Russian prompt for one content brief."""
    own_domain = _own_domain(data) or analysis.own_domain
    keyword_map = {item.keyword.casefold(): item for item in analysis.keywords}
    cluster_keywords = _cluster_keywords(analysis, cluster, target_keyword, keyword_map)
    header = [
        "Ты SEO-редактор. Составь подробный контент-бриф для страницы под поисковый запрос.",
        f"Язык ответа: {project.language}.",
        f"Проект: {project.name}; сайт: {project.site_url or 'не задан'}; "
        f"регион: {project.region or project.city or 'не задан'}.",
        f"Целевой ключ: {target_keyword}; тип страницы: {page_type}.",
        f"Позиция своего сайта: {analysis.own_position or '—'}.",
    ]
    cluster_block: list[str] = ["", "Кластер:"]
    if cluster is not None:
        cluster_block.append(
            f"- id: {cluster.id}; главный ключ: {cluster.main_keyword}; "
            f"интент: {cluster.dominant_intent}; объём: {cluster.total_volume}."
        )
    elif analysis.keywords:
        cluster_block.append("- кластер не найден; ближайшие ключи по общим стемам:")
    else:
        cluster_block.append("- отдельный ключ без кластера.")
    cluster_block.extend(_keyword_lines(cluster_keywords, keyword_map))
    if cluster is not None:
        nearest = _nearest_keywords(
            analysis, target_keyword, known={item.keyword for item in cluster_keywords}
        )
        if nearest:
            cluster_block.append("Дополнительные релевантные ключи:")
            cluster_block.extend(_keyword_lines(nearest, keyword_map))
    adjacent = [item for item in analysis.keywords if getattr(item, "topic_fit", "core") == "adjacent"]
    if adjacent:
        cluster_block.append(
            "Можно упомянуть, не таргетировать: "
            + "; ".join(item.keyword for item in adjacent[:CLUSTER_KEYWORDS_LIMIT])
        )
    opportunity_block = _opportunity_lines(analysis, cluster, target_keyword)
    serp_block = _serp_lines(data, own_domain)
    competitor_block = _competitor_lines(analysis, data, cluster_keywords, own_domain)
    gaps_block = _gaps_lines(analysis, cluster_keywords)
    context_block = _patterns_lines(analysis, data)
    pages_block = _target_pages_lines(cluster)
    cannibalization_block = _cannibalization_lines(cluster)
    url_block = _url_keywords_lines(target_url, url_keywords or [])
    excluded = _excluded_keywords(analysis)
    excluded_block = ["", "Не таргетировать: " + "; ".join(excluded)] if excluded else []
    schema_block = [
        "",
        "Верни только JSON-объект брифа со всеми полями:",
        "{",
        '  "target_keyword": "ключ", "secondary_keywords": ["ключ"],',
        '  "long_tail_keywords": ["ключ"], "search_intent": "commercial",',
        '  "search_intent_reason": "почему", "page_type": "service", "url_slug": "/slug",',
        '  "meta_title": "title до 60", "meta_description": "description до 160",',
        '  "h1": "H1", "outline": [{"h2": "раздел", "h3": ["подзаголовок"],',
        '    "key_points": ["тезис"], "keywords_to_use": ["ключ"], "word_count": 300}],',
        '  "total_word_count": 1800, "total_word_count_reason": "обоснование",',
        '  "entities_and_topics": ["сущность"],',
        '  "faq": [{"question": "вопрос", "answer_hint": "подсказка"}],',
        '  "competitor_analysis": [{"domain": "site1.ru", "position": 2, "covers": "что покрывает",',
        '    "weaknesses": "слабые места", "improvement": "что сделать лучше"}],',
        '  "differentiation": ["как обойти топ"],',
        '  "internal_links": [{"anchor": "анкор", "target_hint": "куда"}],',
        '  "media_and_elements": ["таблица"], "eeat_signals": ["опыт"],',
        '  "schema_markup": ["FAQPage"], "checklist": ["проверка"]',
        "}",
        "Требования: competitor_analysis — только домены из списка выше, с конкретным покрытием "
        "по title/snippet; outline — H2 с keywords_to_use только из переданных ключей; "
        "total_word_count обоснуй длиной и типами страниц топа; FAQ бери из PAA, если они есть; "
        "differentiation построй на свободном спросе рядом с кластером (новые H2/FAQ).",
    ]
    blocks: list[tuple[int, list[str]]] = [
        (0, header),
        (1, cluster_block),
        (1, serp_block),
        (1, competitor_block),
        (1, opportunity_block),
        (1, pages_block),
        (1, url_block),
        (1, cannibalization_block),
        (2, gaps_block),
        (2, context_block),
        (2, excluded_block),
        (0, schema_block),
    ]
    return _assemble_blocks(blocks, MAX_PROMPT_CHARS)


def _assemble_blocks(blocks: list[tuple[int, list[str]]], limit: int) -> str:
    selected: set[int] = set()
    used = 0
    for priority in sorted({item[0] for item in blocks}):
        skipped = False
        for index, (block_priority, lines) in enumerate(blocks):
            if block_priority != priority or not lines:
                continue
            block = "\n".join(lines)
            if used + len(block) + 1 > limit:
                skipped = True
                continue
            selected.add(index)
            used += len(block) + 1
        if skipped and priority > 0:
            break
    return "\n".join("\n".join(blocks[index][1]) for index in range(len(blocks)) if index in selected)[:limit]


def _cluster_opportunities(
    analysis: RunAnalysis,
    cluster: AnalysisCluster | None,
    target_keyword: str,
) -> list[Any]:
    source = list(getattr(analysis, "opportunities", []) or [])
    cluster_tokens = _tokens(target_keyword)
    if cluster is not None:
        cluster_tokens |= _tokens(cluster.main_keyword)
        for item in cluster.keywords:
            cluster_tokens |= _tokens(item.keyword)
    ranked: list[tuple[int, float, Any]] = []
    for item in source:
        keyword = str(getattr(item, "keyword", "") or "")
        overlap = len(cluster_tokens & _tokens(keyword))
        if overlap:
            ranked.append((overlap, getattr(item, "priority_score", 0.0) or 0.0, item))
    ranked.sort(key=lambda row: (-row[0], -row[1], str(getattr(row[2], "keyword", ""))))
    return [row[2] for row in ranked[:15]]


def _metric(value: Any, name: str) -> Any:
    if isinstance(value, dict):
        return value.get(name)
    return getattr(value, name, None)


def _cluster_keywords(
    analysis: RunAnalysis,
    cluster: AnalysisCluster | None,
    target_keyword: str,
    keyword_map: dict[str, Any],
) -> list[Any]:
    if cluster is not None:
        return [item for item in cluster.keywords if _relevant(item)][:CLUSTER_KEYWORDS_LIMIT]
    result: list[Any] = []
    target_info = keyword_map.get(target_keyword.casefold())
    if target_info is not None:
        result.append(target_info)
    known = {item.keyword for item in result}
    result.extend(_nearest_keywords(analysis, target_keyword, known=known))
    return result[:CLUSTER_KEYWORDS_LIMIT]


def _keyword_lines(items: list[Any], keyword_map: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    for item in items[:CLUSTER_KEYWORDS_LIMIT]:
        info = keyword_map.get(item.keyword.casefold())
        lines.append(_keyword_line(item.keyword, info))
    return lines


def _keyword_line(keyword: str, info: Any | None) -> str:
    if info is None:
        return f"  - {keyword}"
    volume = info.volume if info.volume is not None else "—"
    own = info.own_position if info.own_position is not None else "—"
    extras: list[str] = []
    intents = list(getattr(info, "intents", None) or [])
    if intents:
        extras.append("интенты " + ", ".join(intents))
    trends = list(getattr(info, "trends", None) or [])
    if trends:
        extras.append("тренды " + "→".join(str(value) for value in trends))
    features = list(getattr(info, "serp_features", None) or [])
    if features:
        extras.append("SERP " + ", ".join(features))
    extra = f"; {'; '.join(extras)}" if extras else ""
    return (
        f"  - {keyword} (объём {volume}, Kd {_metric(info, 'difficulty') or '—'}, "
        f"CPC {_metric(info, 'cpc') or '—'}, интент {info.intent}, приоритет {info.priority}, "
        f"своя позиция {own}, конкурентов {info.competitors_count}{extra})"
    )


def _nearest_keywords(
    analysis: RunAnalysis,
    target_keyword: str,
    *,
    known: set[str],
) -> list[Any]:
    target_tokens = _tokens(target_keyword)
    candidates = [
        item
        for item in analysis.keywords
        if _relevant(item) and getattr(item, "topic_fit", "core") != "off" and item.keyword not in known
    ]
    scored: list[tuple[int, int, Any]] = []
    for item in candidates:
        overlap = len(target_tokens & _tokens(item.keyword))
        if overlap:
            scored.append((overlap, item.volume or 0, item))
    scored.sort(key=lambda row: (-row[0], -row[1], row[2].keyword))
    result = [row[2] for row in scored[:CLUSTER_KEYWORDS_LIMIT]]
    if result:
        return result
    return sorted(candidates, key=lambda item: -(item.volume or 0))[:CLUSTER_KEYWORDS_LIMIT]


def _serp_lines(data: Mapping[str, Any], own_domain: str | None) -> list[str]:
    organic = (data.get("serp") or {}).get("organic") or []
    lines = ["", "Топ выдачи по целевому ключу:"]
    for item in organic[:TOP_LIMIT]:
        marker = " [свой сайт]" if own_domain and item.get("domain") == own_domain else ""
        lines.append(
            f"- #{item.get('position') or '—'} {item.get('domain')}{marker}: "
            f"{_short(item.get('url'), 120)} | {_short(item.get('title'), 160)} | "
            f"{_short(item.get('description'), SNIPPET_LIMIT)}"
        )
    if len(lines) == 1:
        lines.append("- данных выдачи нет.")
    return lines


def _competitor_lines(
    analysis: RunAnalysis,
    data: Mapping[str, Any],
    cluster_keywords: list[Any],
    own_domain: str | None,
) -> list[str]:
    entries = {str(item.get("domain")): item for item in data.get("competitors") or [] if item.get("domain")}
    domains: list[str] = []
    for domain in analysis.competitors:
        if domain != own_domain and domain not in domains:
            domains.append(domain)
    for domain in entries:
        if domain != own_domain and domain not in domains:
            domains.append(domain)
    positions = {row.keyword: row.positions for row in analysis.coverage_matrix.rows}
    lines = ["", "Конкуренты:"]
    for domain in domains[:COMPETITORS_LIMIT]:
        entry = entries.get(domain) or {}
        found: list[str] = []
        for keyword in cluster_keywords:
            keyword_position = positions.get(keyword.keyword, {}).get(domain)
            if keyword_position is not None:
                found.append(f"{keyword.keyword} → {keyword_position}")
        keywords_count = entry.get("keywords_count")
        volumes = [
            int(item["volume"])
            for item in entry.get("keywords") or []
            if isinstance(item, dict) and isinstance(item.get("volume"), int)
        ]
        total_parts: list[str] = []
        if keywords_count is not None:
            total_parts.append(f"всего ключей: {keywords_count}")
        if volumes:
            total_parts.append(f"суммарный объём: {sum(volumes)}")
        total = f", {', '.join(total_parts)}" if total_parts else ""
        extras: list[str] = []
        if entry.get("backlinks_score") is not None:
            extras.append(f"авторитет {entry.get('backlinks_score')}/100")
        if entry.get("backlinks_domains") is not None:
            extras.append(f"доменов-доноров {entry.get('backlinks_domains')}")
        if entry.get("domain_rank") is not None:
            extras.append(f"рейтинг домена {entry.get('domain_rank')}")
        if entry.get("organic_traffic") is not None:
            extras.append(f"органический трафик {entry.get('organic_traffic')}")
        if entry.get("organic_positions") is not None:
            extras.append(f"органических позиций {entry.get('organic_positions')}")
        extra = f", {', '.join(extras)}" if extras else ""
        coverage = "; ".join(found) if found else "ключи кластера не покрывает"
        competitor_position: Any = entry.get("position") or "—"
        lines.append(f"- {domain}: позиция {competitor_position}{total}{extra}; {coverage}")
    if len(lines) == 1:
        lines.append("- конкурентов нет в данных.")
    return lines


def _gaps_lines(analysis: RunAnalysis, cluster_keywords: list[Any]) -> list[str]:
    keys = {item.keyword for item in cluster_keywords}
    cluster_gaps = [gap for gap in analysis.gaps if gap.keyword in keys]
    other_gaps = [gap for gap in analysis.gaps if gap.keyword not in keys]
    lines = ["", "Gaps:"]
    if cluster_gaps:
        lines.append("Разрывы по кластеру:")
        lines.extend(_gap_line(gap) for gap in cluster_gaps[:5])
    if other_gaps:
        lines.append("Прочие разрывы:")
        lines.extend(_gap_line(gap) for gap in other_gaps[:5])
    if len(lines) == 1:
        lines.append("- разрывов нет.")
    return lines


def _gap_line(gap: Any) -> str:
    return (
        f"- {gap.keyword} ({gap.gap_type}, объём {gap.volume or '—'}, приоритет {gap.priority}); {gap.reason}"
    )


def _patterns_lines(analysis: RunAnalysis, data: Mapping[str, Any]) -> list[str]:
    patterns = analysis.serp_patterns
    lines = [
        "",
        f"Выдача: title ~{patterns.avg_title_length or '—'}, description ~"
        f"{patterns.avg_description_length or '—'}, типы: {patterns.page_types}, "
        f"коммерческих: {patterns.commercial_share}, информационных: {patterns.informational_share}.",
    ]
    terms = ", ".join(item.term for item in patterns.frequent_title_terms[:5])
    if terms:
        lines.append(f"Термины title: {terms}")
    questions = list(patterns.questions)
    related = list(patterns.related_searches)
    if patterns.serp_features:
        lines.append("SERP-фичи: " + ", ".join(patterns.serp_features))
    if patterns.paa_present is not None:
        lines.append(f"PAA в выдаче: {'есть' if patterns.paa_present else 'нет'}")
    if patterns.ai_overview_present is not None:
        lines.append(f"AI Overview в выдаче: {'есть' if patterns.ai_overview_present else 'нет'}")
    lines.append("PAA: " + ("; ".join(questions[:8]) if questions else "нет данных."))
    lines.append("Похожие запросы: " + ("; ".join(related[:8]) if related else "нет данных."))
    return lines


def _opportunity_lines(
    analysis: RunAnalysis,
    cluster: AnalysisCluster | None,
    target_keyword: str,
) -> list[str]:
    items = _cluster_opportunities(analysis, cluster, target_keyword)
    if not items:
        return []
    lines = [
        "",
        "Свободный спрос рядом с кластером (новые H2 и FAQ; этого нет у конкурентов):",
    ]
    for item in items:
        kd = _metric(item, "difficulty")
        cpc = _metric(item, "cpc")
        lines.append(
            f"- {getattr(item, 'keyword', '')} (объём {getattr(item, 'volume', None) or '—'}, "
            f"Kd {kd if kd is not None else '—'}, CPC {cpc if cpc is not None else '—'}, "
            f"интент {getattr(item, 'intent', '—')}); "
            f"{_short(getattr(item, 'reason', ''), 180)}"
        )
    return lines


def _own_domain(data: Mapping[str, Any]) -> str | None:
    own = data.get("own")
    if isinstance(own, Mapping):
        domain = own.get("domain")
        return str(domain) if domain else None
    return None


def _tokens(text: str) -> set[str]:
    return {token for token in re.findall(r"[a-zа-яё0-9]+", text.casefold()) if len(token) >= 3}


def _relevant(value: object) -> bool:
    return getattr(value, "is_relevant", True) is not False


def _short(value: Any, limit: int) -> str:
    text = " ".join(str(value or "").split())
    return text[:limit]


def _excluded_keywords(analysis: RunAnalysis) -> list[str]:
    result: list[str] = []
    for item in list(getattr(analysis, "excluded_keywords", []) or []):
        keyword = getattr(item, "keyword", None) or (item.get("keyword") if isinstance(item, dict) else None)
        reason = getattr(item, "detail", None) or getattr(item, "reason", None)
        if reason is None and isinstance(item, dict):
            reason = item.get("detail") or item.get("reason")
        if keyword:
            result.append(f"{keyword} — {reason}" if reason else str(keyword))
        else:
            result.append(str(item))
    return result


def _target_pages_lines(cluster: AnalysisCluster | None) -> list[str]:
    if cluster is None or not cluster.target_pages:
        return []
    lines = ["", "Существующие страницы кластера:"]
    for page in cluster.target_pages[:3]:
        extras: list[str] = []
        if page.organic_traffic is not None:
            extras.append(f"трафик {page.organic_traffic}")
        if page.traffic_percent is not None:
            extras.append(f"доля трафика {page.traffic_percent}%")
        if page.intent_breakdown:
            intents = ", ".join(f"{name} {count}" for name, count in sorted(page.intent_breakdown.items()))
            extras.append(f"интенты {intents}")
        suffix = f" ({'; '.join(extras)})" if extras else ""
        lines.append(f"- {page.url}{suffix}")
    return lines


def _url_keywords_lines(
    target_url: str | None,
    items: list[dict[str, Any]],
) -> list[str]:
    if not target_url or not items:
        return []
    lines = ["", f"Текущие ключи URL {target_url}:"]
    for item in items[:30]:
        keyword = item.get("keyword")
        if not keyword:
            continue
        position = item.get("position")
        volume = item.get("volume")
        kd = item.get("keyword_difficulty")
        traffic = item.get("traffic")
        intents = item.get("intents") or []
        parts = [
            f"позиция {position if position is not None else '—'}",
            f"объём {volume if volume is not None else '—'}",
            f"Kd {kd if kd is not None else '—'}",
        ]
        if intents:
            parts.append("интенты " + ", ".join(str(value) for value in intents))
        if traffic is not None:
            parts.append(f"трафик {traffic}")
        lines.append(f"- {keyword} ({'; '.join(parts)})")
    return lines if len(lines) > 2 else []


def _cannibalization_lines(cluster: AnalysisCluster | None) -> list[str]:
    if cluster is None or not cluster.cannibalization:
        return []
    lines = ["", "Возможная каннибализация:"]
    for entry in cluster.cannibalization[:3]:
        lines.append(f"- {entry.url}: пересекаются ключи {', '.join(entry.keywords)}")
    return lines
