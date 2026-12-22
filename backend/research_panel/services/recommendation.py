"""LLM recommendations built from a research snapshot."""

from __future__ import annotations

import json
import time
from collections.abc import Mapping
from typing import Any

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from research_panel.core.config import Settings
from research_panel.core.exceptions import Conflict, DomainError, NotFound, ValidationFailed
from research_panel.core.logging import get_logger
from research_panel.models.enums import RecommendationStatus, ServiceName
from research_panel.models.project import Project
from research_panel.models.recommendation import Recommendation
from research_panel.models.run import Run
from research_panel.models.snapshot import Snapshot
from research_panel.providers.base import LlmClientProtocol, ProviderError
from research_panel.providers.llm import DEFAULT_MODEL, MAX_ATTEMPTS, RETRY_BUDGET
from research_panel.providers.registry import build_llm_provider
from research_panel.repositories.project import ProjectRepository
from research_panel.repositories.query import QueryRepository
from research_panel.repositories.recommendation import RecommendationRepository
from research_panel.repositories.run import RunRepository
from research_panel.repositories.semrush import KeywordMetricRepository
from research_panel.repositories.snapshot import SnapshotRepository
from research_panel.schemas.recommendation import RecommendationPayload
from research_panel.services.keyword_analysis import build_analysis, to_analysis_payload
from research_panel.services.semrush_insights import (
    attach_competitor_context,
    keyword_metrics_payload,
    load_semrush_insights,
)
from research_panel.services.service_config import ServiceConfigService

logger = get_logger(__name__)


def _elapsed_ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


class RecommendationService:
    """Generates and stores structured content recommendations."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._runs = RunRepository(session)
        self._projects = ProjectRepository(session)
        self._queries = QueryRepository(session)
        self._snapshots = SnapshotRepository(session)
        self._recommendations = RecommendationRepository(session)
        self._configs = ServiceConfigService(session, settings)

    async def generate(self, run_id: int, *, llm: LlmClientProtocol | None = None) -> Recommendation:
        """Generate a recommendation for a finished run and persist it."""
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
        config = await self._configs.get(ServiceName.LLM)
        client = llm
        owned_client: LlmClientProtocol | None = None
        if client is None:
            client = build_llm_provider(config)
            if client is None:
                message = "LLM не настроен — добавьте ключ OpenCode Go в настройках"
                raise ValidationFailed(message, code="llm_not_configured")
            owned_client = client
        query_text = await self._query_text(run, project)
        model = config.model or DEFAULT_MODEL
        raw_data = dict(snapshot.data or {})
        competitor_entries = raw_data.get("competitors")
        if isinstance(competitor_entries, list):
            raw_data["competitors"] = await attach_competitor_context(
                self._session,
                project.id,
                [item for item in competitor_entries if isinstance(item, dict)],
            )
        metrics = keyword_metrics_payload(
            await KeywordMetricRepository(self._session).list_by_project(project.id)
        )
        insights = await load_semrush_insights(self._session, project.id)
        prompt = build_prompt(
            project,
            query_text,
            snapshot,
            language=project.language,
            snapshot_data=raw_data,
            keyword_metrics=metrics or None,
            semrush=insights or None,
        )
        valid_cluster_ids = _cluster_ids(
            snapshot.data or {},
            keyword_metrics=metrics or None,
            semrush=insights or None,
        )
        opportunity_keywords = _opportunity_keywords(
            snapshot.data or {},
            keyword_metrics=metrics or None,
            semrush=insights or None,
        )
        started = time.monotonic()
        try:
            recommendation = await self._generate(
                client,
                run,
                model,
                prompt,
                valid_cluster_ids=valid_cluster_ids,
                opportunity_keywords=opportunity_keywords,
            )
        finally:
            if owned_client is not None:
                closer = getattr(owned_client, "aclose", None)
                if callable(closer):
                    await closer()
        await self._update_source_status(snapshot, recommendation, _elapsed_ms(started))
        return recommendation

    async def _update_source_status(
        self,
        snapshot: Snapshot,
        recommendation: Recommendation,
        duration_ms: int,
    ) -> None:
        succeeded = recommendation.status is RecommendationStatus.SUCCESS
        snapshot.source_statuses = {
            **snapshot.source_statuses,
            "llm": {
                "status": "success" if succeeded else "error",
                "error": recommendation.error,
                "items": 1 if succeeded else 0,
                "duration_ms": duration_ms,
            },
        }
        await self._session.commit()

    async def _generate(
        self,
        client: LlmClientProtocol,
        run: Run,
        model: str,
        prompt: str,
        *,
        valid_cluster_ids: set[str],
        opportunity_keywords: set[str],
    ) -> Recommendation:
        recommendation = Recommendation(
            run_id=run.id,
            project_id=run.project_id,
            query_id=run.query_id,
            model=model,
            prompt=prompt,
            status=RecommendationStatus.ERROR,
            payload={},
        )
        raw: dict[str, Any] = {}
        payload: RecommendationPayload | None = None
        validation_error: str | None = None
        deadline = time.monotonic() + RETRY_BUDGET
        for attempt in range(1, MAX_ATTEMPTS + 1):
            request_prompt = prompt if attempt == 1 else build_repair_prompt(prompt, raw, validation_error)
            try:
                raw = await client.complete(request_prompt, model=model)
            except DomainError as error:
                recommendation.error = error.message
                recommendation.error_code = error.code
                recommendation.payload = {"raw": _raw_text(raw)}
                break
            except ProviderError as error:
                recommendation.error = format_provider_error(error)
                recommendation.error_code = provider_error_code(error)
                recommendation.payload = {"raw": _raw_text(raw)}
                break
            payload, validation_error = _validate(raw)
            if payload is not None:
                break
            logger.warning(
                "recommendation attempt %s/%s failed: kind=validation",
                attempt,
                MAX_ATTEMPTS,
            )
            if attempt >= MAX_ATTEMPTS or time.monotonic() >= deadline:
                break
        if payload is not None:
            payload = _filter_cluster_plan(payload, valid_cluster_ids, recommendation.id)
            payload = _filter_opportunity_plan(
                payload,
                opportunity_keywords,
                valid_cluster_ids,
                recommendation.id,
            )
            recommendation.status = RecommendationStatus.SUCCESS
            recommendation.payload = payload.model_dump()
        elif recommendation.error_code is None:
            recommendation.error = f"invalid_response: {validation_error}"
            recommendation.error_code = "invalid_response"
        if recommendation.payload == {}:
            recommendation.payload = {"raw": _raw_text(raw)}
        await self._recommendations.create(recommendation)
        await self._session.commit()
        return recommendation

    async def _query_text(self, run: Run, project: Project) -> str:
        if run.query_id is not None:
            query = await self._queries.get(project.id, run.query_id)
            if query is not None:
                return query.text
        if project.main_query_id is not None:
            main = await self._queries.get(project.id, project.main_query_id)
            if main is not None:
                return main.text
        return project.name


def provider_error_code(error: ProviderError) -> str:
    return str(getattr(error, "code", None) or error.kind.value)


def format_provider_error(error: ProviderError) -> str:
    code = provider_error_code(error)
    status = f" HTTP {error.status_code}" if error.status_code is not None else ""
    return f"{code}{status}: {error.message}"


def _validate(raw: dict[str, Any]) -> tuple[RecommendationPayload | None, str | None]:
    try:
        return RecommendationPayload.model_validate(raw), None
    except ValidationError as error:
        return None, str(error)


def build_repair_prompt(prompt: str, raw: dict[str, Any], validation_error: str | None) -> str:
    """Ask the model to repair a payload that failed schema validation."""
    issues = (validation_error or "неизвестная ошибка схемы")[:2000]
    previous = json.dumps(raw, ensure_ascii=False)[:4000]
    return "\n".join(
        [
            prompt,
            "",
            "Предыдущий ответ не прошёл проверку схемы.",
            f"Ошибки схемы: {issues}",
            f"Предыдущий ответ: {previous}",
            "Верни только исправленный JSON-объект по схеме из задания, без пояснений.",
        ]
    )


def _raw_text(raw: dict[str, Any]) -> str:
    return json.dumps(raw, ensure_ascii=False)[:4000]


def build_prompt(
    project: Project,
    query_text: str,
    snapshot: Snapshot,
    *,
    language: str,
    snapshot_data: dict[str, Any] | None = None,
    keyword_metrics: Mapping[str, Mapping[str, Any]] | None = None,
    semrush: Mapping[str, Any] | None = None,
) -> str:
    """Build a bounded Russian prompt with the collected research data."""
    data = dict(snapshot_data) if snapshot_data is not None else dict(snapshot.data or {})
    params = data.get("params") or {}
    region = params.get("region") or {}
    region_label = region.get("label") if isinstance(region, dict) else None
    serp = data.get("serp") or {}
    competitors = data.get("competitors") or []
    union = data.get("keywords_union") or []
    missed = data.get("missed") or []
    related = data.get("related") or {}
    own = data.get("own") or {}

    lines: list[str] = [
        "Ты SEO-аналитик. Составь рекомендации по улучшению страницы под поисковый запрос.",
        f"Язык ответа: {language}.",
        "",
        "Параметры проекта:",
        f"- Название: {project.name}",
        f"- Главный запрос: {query_text}",
        f"- Регион: {region_label or 'не задан'}",
        f"- Поисковик: {params.get('engine')}, устройство: {params.get('device')}",
        f"- Наш сайт: {project.site_url or 'не задан'}",
    ]
    analysis = _analysis_payload(data, keyword_metrics=keyword_metrics, semrush=semrush)
    lines.extend(_analysis_block(analysis))
    lines.extend(_serp_block(serp, _own_domain(data)))
    lines.extend(_competitor_block(competitors))
    lines.extend(_own_block(own))
    lines.extend(_opportunities_block(analysis))
    lines.extend(_keywords_block(union, missed, analysis))
    lines.extend(_related_block(related))
    lines.extend(
        [
            "",
            "Верни только JSON-объект по схеме:",
            "{",
            '  "title": "улучшенный title до 60 символов",',
            '  "description": "улучшенный meta description до 160 символов",',
            '  "h1": "заголовок H1",',
            '  "summary": "как переформулировать наш контент, чтобы обойти топ",',
            '  "content_plan": {',
            '    "h1": "заголовок плана",',
            '    "sections": [{"h2": "раздел", "points": ["пункт"]}],',
            '    "lsi": ["lsi-слово"],',
            '    "notes": "необязательные заметки"',
            "  },",
            '  "competitor_insights": [',
            '    {"domain": "домен", "strengths": "сильные стороны",',
            '     "weaknesses": "слабые стороны", "take": "что взять",',
            '     "avoid": "чего избежать",',
            '     "title_suggestion": "title для нас",',
            '     "description_suggestion": "description для нас"}',
            "  ],",
            '  "keyword_strategy": {',
            '    "primary": "главный ключ", "secondary": ["ключ"],',
            '    "long_tail": ["длинный ключ"],',
            '    "excluded": [{"keyword": "ключ", "reason": "причина"}]',
            "  },",
            '  "cluster_plan": [',
            '    {"cluster_id": "cluster-1", "page_type": "service",',
            '     "target_url_hint": "/uslugi/primеr", "priority": "high",',
            '     "rationale": "обоснование"}',
            "  ],",
            '  "quick_wins": ["быстрое улучшение"],',
            '  "opportunity_plan": [',
            '    {"keyword": "ключ из свободного спроса", "volume": 100, "difficulty": 20,',
            '     "action": "new_page", "target_cluster_id": null, "rationale": "почему"}',
            "  ]",
            "}",
            f"Секций content_plan должно быть минимум 3. Списки LSI и points — на языке {language}. "
            "keyword_strategy и quick_wins учитывай Kd: быстрые победы — низкий Kd и позиция 8–20. "
            "Свободный спрос распредели в opportunity_plan по существующим кластерам или новым "
            "страницам; keyword бери только из блока свободного спроса, target_cluster_id — только "
            "реальные cluster_id. cluster_plan и opportunity_plan опирай на блок анализа.",
        ]
    )
    return "\n".join(lines)


def _analysis_payload(
    data: dict[str, Any],
    *,
    keyword_metrics: Mapping[str, Mapping[str, Any]] | None = None,
    semrush: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    raw = data.get("analysis")
    if isinstance(raw, dict) and raw.get("keywords") and not keyword_metrics and not semrush:
        return raw
    return to_analysis_payload(build_analysis(data, keyword_metrics=keyword_metrics, semrush=semrush))


def _cluster_ids(
    data: dict[str, Any],
    *,
    keyword_metrics: Mapping[str, Mapping[str, Any]] | None = None,
    semrush: Mapping[str, Any] | None = None,
) -> set[str]:
    analysis = _analysis_payload(data, keyword_metrics=keyword_metrics, semrush=semrush)
    return {str(item.get("id")) for item in analysis.get("clusters") or [] if item.get("id")}


def _opportunity_keywords(
    data: dict[str, Any],
    *,
    keyword_metrics: Mapping[str, Mapping[str, Any]] | None = None,
    semrush: Mapping[str, Any] | None = None,
) -> set[str]:
    analysis = _analysis_payload(data, keyword_metrics=keyword_metrics, semrush=semrush)
    return {
        str(item.get("keyword")).casefold()
        for item in analysis.get("opportunities") or []
        if item.get("keyword")
    }


def _filter_opportunity_plan(
    payload: RecommendationPayload,
    allowed_keywords: set[str],
    valid_cluster_ids: set[str],
    recommendation_id: int,
) -> RecommendationPayload:
    filtered = [
        item
        for item in payload.opportunity_plan
        if item.keyword.casefold() in allowed_keywords
        and (item.target_cluster_id is None or item.target_cluster_id in valid_cluster_ids)
    ]
    if len(filtered) != len(payload.opportunity_plan):
        logger.warning(
            "recommendation %s: dropped %s opportunity_plan items with unknown keyword or cluster_id",
            recommendation_id,
            len(payload.opportunity_plan) - len(filtered),
        )
    return payload.model_copy(update={"opportunity_plan": filtered})


def _filter_cluster_plan(
    payload: RecommendationPayload,
    valid_cluster_ids: set[str],
    recommendation_id: int,
) -> RecommendationPayload:
    filtered = [item for item in payload.cluster_plan if item.cluster_id in valid_cluster_ids]
    if len(filtered) != len(payload.cluster_plan):
        logger.warning(
            "recommendation %s: dropped %s cluster_plan items with unknown cluster_id",
            recommendation_id,
            len(payload.cluster_plan) - len(filtered),
        )
    return payload.model_copy(update={"cluster_plan": filtered})


def _own_domain(data: dict[str, Any]) -> str | None:
    own = data.get("own")
    if isinstance(own, dict) and own.get("domain"):
        return str(own["domain"])
    return None


def _analysis_block(analysis: dict[str, Any]) -> list[str]:
    lines = ["", "Детерминированный анализ:"]
    lines.append(f"- Позиция своего сайта: {analysis.get('own_position') or '—'}")
    lines.append(f"- Домен: {analysis.get('own_domain') or 'не задан'}")
    gaps = [gap for gap in analysis.get("gaps") or [] if gap.get("is_relevant", True) is not False]
    if gaps:
        lines.append("Упущенные ключи (gaps):")
        metrics = _keyword_metrics(analysis)
        for gap in gaps[:10]:
            kd = _metric(gap, "difficulty")
            if kd is None:
                kd = metrics.get(str(gap.get("keyword") or "").casefold(), {}).get("difficulty")
            lines.append(
                f"  - {gap.get('keyword')} (тип {gap.get('gap_type')}, объём {gap.get('volume') or '—'}, "
                f"Kd {kd if kd is not None else '—'}, приоритет {gap.get('priority')}); "
                f"{_short(gap.get('reason'), 160)}"
            )
    clusters = analysis.get("clusters") or []
    if clusters:
        lines.append("Кластеры:")
        for cluster in clusters[:10]:
            lines.append(
                f"  - {cluster.get('id')}: {cluster.get('main_keyword')} "
                f"({cluster.get('page_type')}, объём {cluster.get('total_volume')}, "
                f"приоритет {cluster.get('avg_priority')})"
            )
    excluded = analysis.get("excluded_keywords") or []
    if excluded:
        labels: list[str] = []
        for item in excluded[:10]:
            if isinstance(item, dict):
                keyword = item.get("keyword")
                reason = item.get("detail") or item.get("reason")
                labels.append(f"{keyword} — {reason}" if reason else str(keyword))
            else:
                labels.append(str(item))
        lines.append("Не таргетировать: " + "; ".join(labels))
    patterns = analysis.get("serp_patterns") or {}
    if patterns:
        lines.append(
            f"Выдача: title ~{patterns.get('avg_title_length') or '—'} символов, "
            f"description ~{patterns.get('avg_description_length') or '—'}; "
            f"типы страниц: {patterns.get('page_types')}; "
            f"коммерческих {patterns.get('commercial_share')}; "
            f"запрос в title у {patterns.get('keyword_in_title_share')}."
        )
        terms = [item.get("term") for item in patterns.get("frequent_title_terms") or []][:5]
        if terms:
            lines.append("Частые термины title: " + ", ".join(str(term) for term in terms))
        features = [str(item) for item in patterns.get("serp_features") or []]
        if features:
            lines.append("SERP-фичи запросов: " + ", ".join(features))
        paa = patterns.get("paa_present")
        ai_overview = patterns.get("ai_overview_present")
        if paa is not None or ai_overview is not None:
            lines.append(f"PAA: {'есть' if paa else 'нет'}; AI Overview: {'есть' if ai_overview else 'нет'}.")
    coverage = analysis.get("coverage_matrix") or {}
    rows = coverage.get("rows") or []
    if rows:
        lines.append("Покрытие конкурентов (ключ → позиции):")
        for row in rows[:5]:
            lines.append(f"  - {row.get('keyword')}: {row.get('positions')}")
    quick_wins = analysis.get("quick_wins") or []
    if quick_wins:
        lines.append("Быстрые победы 8–20:")
        for item in quick_wins[:20]:
            previous = item.get("position_previous")
            volume = item.get("volume")
            lines.append(
                f"  - {item.get('keyword')} (позиция {item.get('position') or '—'}, "
                f"было {previous if previous is not None else '—'}, "
                f"объём {volume if volume is not None else '—'}, "
                f"URL {item.get('url') or '—'})"
            )
    return lines


def _opportunities_block(analysis: dict[str, Any]) -> list[str]:
    items = sorted(
        analysis.get("opportunities") or [],
        key=lambda item: -(item.get("priority_score") or 0),
    )[:30]
    if not items:
        return ["", "Свободный спрос: нет данных."]
    lines = [
        "",
        "Свободный спрос (спрос есть, но его нет ни у конкурентов, ни в выдаче, ни у нас):",
    ]
    metrics = _keyword_metrics(analysis)
    for item in items:
        metric = metrics.get(str(item.get("keyword") or "").casefold(), {})
        kd = _metric(item, "difficulty")
        if kd is None:
            kd = metric.get("difficulty")
        cpc = _metric(item, "cpc")
        if cpc is None:
            cpc = metric.get("cpc")
        sources = ", ".join(str(source) for source in item.get("sources") or [])
        lines.append(
            f"- {item.get('keyword')} (объём {item.get('volume') or '—'}, "
            f"Kd {kd if kd is not None else '—'}, CPC {cpc if cpc is not None else '—'}, "
            f"интент {item.get('intent')}, приоритет {item.get('priority')}, источники: {sources}); "
            f"{_short(item.get('reason'), 180)}"
        )
    return lines


def _keyword_metrics(analysis: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        str(item.get("keyword") or "").casefold(): item
        for item in analysis.get("keywords") or []
        if item.get("keyword")
    }


def _metric(value: Any, name: str) -> Any:
    if isinstance(value, dict):
        return value.get(name)
    return getattr(value, name, None)


def _serp_block(serp: dict[str, Any], own_domain: str | None) -> list[str]:
    lines = ["", "ТОП-10 выдачи:"]
    for item in (serp.get("organic") or [])[:10]:
        marker = " [свой сайт]" if own_domain and item.get("domain") == own_domain else ""
        lines.append(
            f"- #{item.get('position') or '—'} {item.get('domain')}{marker}: "
            f"{_short(item.get('url'), 120)} | {_short(item.get('title'), 160)}"
            f" | {_short(item.get('description'), 200)}"
        )
    questions = serp.get("paa") or []
    if questions:
        lines.append("Люди также спрашивают: " + "; ".join(_short(text, 120) for text in questions[:10]))
    return lines


def _competitor_block(competitors: list[dict[str, Any]]) -> list[str]:
    lines = ["", "Что делают конкуренты:"]
    for entry in competitors[:30]:
        meta = entry.get("meta") or {}
        extras: list[str] = []
        if entry.get("backlinks_score") is not None:
            extras.append(f"авторитет {entry.get('backlinks_score')}/100")
        if entry.get("backlinks_domains") is not None:
            extras.append(f"доменов-доноров {entry.get('backlinks_domains')}")
        if entry.get("domain_rank") is not None:
            extras.append(f"рейтинг домена {entry.get('domain_rank')}")
        if entry.get("organic_traffic") is not None:
            extras.append(f"органический трафик домена {entry.get('organic_traffic')}")
        if entry.get("organic_positions") is not None:
            extras.append(f"органических позиций {entry.get('organic_positions')}")
        extra = f"; {', '.join(extras)}" if extras else ""
        lines.append(
            f"- {entry.get('domain')} (позиция {entry.get('position') or '—'}{extra}): "
            f"title: {_short(meta.get('title'), 160)}; "
            f"description: {_short(meta.get('description'), 220)}; "
            f"h1: {_short(meta.get('h1'), 120)}"
        )
    return lines


def _own_block(own: dict[str, Any]) -> list[str]:
    if not own:
        return ["", "Наш сайт не задан — дай общие рекомендации."]
    meta = own.get("meta") or {}
    return [
        "",
        "Наш сайт:",
        f"- title: {_short(meta.get('title'), 160)}",
        f"- description: {_short(meta.get('description'), 220)}",
        f"- h1: {_short(meta.get('h1'), 120)}",
    ]


def _keywords_block(
    union: list[dict[str, Any]],
    missed: list[dict[str, Any]],
    analysis: dict[str, Any],
) -> list[str]:
    metrics = _keyword_metrics(analysis)
    excluded = {
        str(item.get("keyword") or "").casefold()
        for item in analysis.get("excluded_keywords") or []
        if item.get("keyword")
    }

    def keep(item: dict[str, Any]) -> bool:
        keyword = str(item.get("keyword") or "").casefold()
        if not _dict_relevant(item) or keyword in excluded:
            return False
        info = metrics.get(keyword)
        return info is None or bool(info.get("is_relevant", True))

    lines = ["", "Топ ключей конкурентов (объём, конкуренты):"]
    union = [item for item in union if keep(item)]
    missed = [item for item in missed if keep(item)]
    for item in sorted(union, key=lambda row: -(row.get("volume") or 0))[:50]:
        volume = item.get("volume") or "—"
        kd = _metric(item, "difficulty")
        if kd is None:
            kd = metrics.get(str(item.get("keyword") or "").casefold(), {}).get("difficulty")
        lines.append(
            f"- {item.get('keyword')} (объём {volume}, Kd {kd if kd is not None else '—'}, "
            f"конкурентов: {item.get('competitors_count')})"
        )
    lines.append("")
    lines.append("Упущенные ключи (missed):")
    for item in sorted(missed, key=lambda row: -(row.get("volume") or 0))[:30]:
        kd = _metric(item, "difficulty")
        if kd is None:
            kd = metrics.get(str(item.get("keyword") or "").casefold(), {}).get("difficulty")
        lines.append(
            f"- {item.get('keyword')} (объём {item.get('volume') or '—'}, "
            f"Kd {kd if kd is not None else '—'}, тип: {item.get('kind')})"
        )
    return lines


def _related_block(related: dict[str, Any]) -> list[str]:
    questions = related.get("questions") or []
    if not questions:
        return []
    return ["", "Вопросы из related: " + "; ".join(_short(text, 120) for text in questions[:15])]


def _dict_relevant(value: Any) -> bool:
    return not isinstance(value, dict) or value.get("is_relevant", True) is not False


def _short(value: Any, limit: int) -> str:
    text = " ".join(str(value or "").split())
    return text[:limit]
