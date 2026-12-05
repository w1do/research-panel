"""Research records written through backend models for MCP tests."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from research_panel.core.config import Settings
from research_panel.core.security import SecretCipher
from research_panel.models.enums import (
    RecommendationStatus,
    RunKind,
    RunStatus,
    ServiceName,
    TriggeredBy,
)
from research_panel.models.project import Project
from research_panel.models.query import KeyQuery
from research_panel.models.recommendation import Recommendation
from research_panel.models.run import Run
from research_panel.models.service_setting import ServiceSetting
from research_panel.models.snapshot import Snapshot
from sqlalchemy.ext.asyncio import AsyncSession

QUERY_TEXT = "seo продвижение"
SECOND_QUERY_TEXT = "seo аудит"
REGION_LABEL = "Москва"


def _keyword(keyword: str, volume: int, position: int, domain: str) -> dict[str, Any]:
    return {
        "keyword": keyword,
        "position": position,
        "volume": volume,
        "url": f"https://{domain}/page",
        "source": "keysso",
    }


def snapshot_data() -> dict[str, Any]:
    """Snapshot payload shaped like ResearchService writes it."""
    serp = [
        {
            "position": position,
            "url": f"https://alpha{position}.ru/page",
            "domain": f"alpha{position}.ru",
            "title": f"Альфа {position} — SEO",
            "description": f"Описание выдачи {position}",
        }
        for position in range(1, 13)
    ]
    competitors = [
        {
            "domain": "alpha1.ru",
            "url": "https://alpha1.ru/page",
            "position": 1,
            "in_serp": True,
            "is_registry": True,
            "title": "Альфа 1 — SEO",
            "description": "Описание выдачи 1",
            "meta": {
                "title": "Конкурент Альфа — SEO-продвижение",
                "description": "Описание альфа-конкурента для выдачи",
                "h1": "SEO-продвижение под ключ",
                "canonical": None,
                "error": None,
            },
            "keywords": [
                _keyword("seo продвижение", 5000, 1, "alpha1.ru"),
                _keyword("seo аудит", 1500, 2, "alpha1.ru"),
                _keyword("seo услуги", 800, 3, "alpha1.ru"),
            ],
            "keywords_count": 3,
            "traffic": 1200.5,
            "visibility": 0.31,
        },
        {
            "domain": "beta.ru",
            "url": "https://beta.ru/page",
            "position": 3,
            "in_serp": True,
            "is_registry": True,
            "title": "Бета — SEO",
            "description": "Описание выдачи 3",
            "meta": {
                "title": "Бета — агентство",
                "description": "Короткое описание беты",
                "h1": "Бета",
                "canonical": None,
                "error": None,
            },
            "keywords": [
                _keyword("seo продвижение", 5000, 3, "beta.ru"),
                _keyword("seo услуги", 800, 5, "beta.ru"),
                _keyword("seo цена", 400, 7, "beta.ru"),
            ],
            "keywords_count": 3,
            "traffic": 700.0,
            "visibility": 0.18,
        },
    ]
    own = {
        "domain": "own.ru",
        "url": "https://own.ru",
        "position": None,
        "in_serp": False,
        "is_registry": False,
        "title": "Наш сайт",
        "description": "Наше описание",
        "meta": {
            "title": "Наш сайт — SEO",
            "description": "Наше описание страницы",
            "h1": "Наш заголовок",
            "canonical": None,
            "error": None,
        },
        "keywords": [_keyword("seo аудит", 1500, 12, "own.ru")],
        "keywords_count": 1,
        "traffic": 50.0,
        "visibility": 0.02,
    }
    union = [
        {
            "keyword": "seo продвижение",
            "volume": 5000,
            "competitors_count": 2,
            "best_position": 1,
            "covered_by": [
                {"domain": "alpha1.ru", "position": 1},
                {"domain": "beta.ru", "position": 3},
            ],
        },
        {
            "keyword": "seo аудит",
            "volume": 1500,
            "competitors_count": 1,
            "best_position": 2,
            "covered_by": [{"domain": "alpha1.ru", "position": 2}],
        },
        {
            "keyword": "seo услуги",
            "volume": 800,
            "competitors_count": 2,
            "best_position": 3,
            "covered_by": [
                {"domain": "alpha1.ru", "position": 3},
                {"domain": "beta.ru", "position": 5},
            ],
        },
        {
            "keyword": "seo цена",
            "volume": 400,
            "competitors_count": 1,
            "best_position": 7,
            "covered_by": [{"domain": "beta.ru", "position": 7}],
        },
    ]
    missed = [
        {
            "keyword": "seo под ключ",
            "volume": 900,
            "source": "serpapi",
            "covered_by": [],
            "kind": "missed",
        },
        {
            "keyword": "seo аудит цена",
            "volume": 700,
            "source": "keysso",
            "covered_by": [],
            "kind": "tail",
        },
        {
            "keyword": "seo продвижение москва",
            "volume": 600,
            "source": "semrush",
            "covered_by": ["alpha1.ru"],
            "kind": "gap",
        },
    ]
    return {
        "params": {
            "engine": "google",
            "region": {
                "code": "msk",
                "label": REGION_LABEL,
                "country": "RU",
                "keysso_base": "msk",
                "semrush_database": "ru",
            },
            "device": "desktop",
            "language": "ru",
        },
        "serp": {
            "organic": serp,
            "paa": ["Что такое SEO?"],
            "related_searches": ["seo цена"],
            "suggestions": ["seo москва"],
        },
        "competitors": competitors,
        "missed": missed,
        "related": {
            "questions": ["Что такое SEO?", "Сколько стоит SEO?"],
            "searches": ["seo цена"],
            "suggestions": ["seo москва"],
        },
        "own": own,
        "keywords_union": union,
        "keysso_dashboard": None,
    }


def recommendation_payload() -> dict[str, Any]:
    """Validated LLM recommendation payload."""
    return {
        "title": "SEO-продвижение под ключ",
        "description": "Запустим SEO-продвижение и приведём клиентов из поиска.",
        "h1": "SEO-продвижение под ключ",
        "summary": "Усилить контент и добавить кейсы клиентов.",
        "content_plan": {
            "h1": "SEO-продвижение под ключ",
            "sections": [
                {"h2": "Цены", "points": ["Пакеты услуг", "Сроки"]},
                {"h2": "Кейсы", "points": ["Кейс 1", "Кейс 2"]},
                {"h2": "Процесс", "points": ["Аудит", "Стратегия", "Отчёт"]},
            ],
            "lsi": ["продвижение сайта", "позиции"],
            "notes": "Добавить отзывы.",
        },
        "competitor_insights": [
            {
                "domain": "alpha1.ru",
                "strengths": "сильный контент",
                "weaknesses": "нет кейсов",
                "take": "структура кейсов с цифрами",
                "avoid": "перегруженное меню",
                "title_suggestion": "SEO-продвижение: кейсы и цены",
                "description_suggestion": "Продвижение с отчётом по позициям.",
            },
            {
                "domain": "beta.ru",
                "strengths": "цены на видном месте",
                "weaknesses": "слабый title",
                "take": "блок цен над первым экраном",
                "avoid": "мелкий шрифт в прайсе",
                "title_suggestion": "SEO-продвижение с ценами",
                "description_suggestion": "Пакеты услуг и кейсы агентства.",
            },
        ],
        "keyword_strategy": {
            "primary": "seo продвижение",
            "secondary": ["seo аудит", "seo услуги"],
            "long_tail": ["seo продвижение под ключ"],
            "excluded": [{"keyword": "seo бесплатно", "reason": "Нецелевой запрос."}],
        },
        "cluster_plan": [
            {
                "cluster_id": "cluster-1",
                "page_type": "service",
                "target_url_hint": "/uslugi/seo",
                "priority": "high",
                "rationale": "Кластер закрывает основной спрос.",
            }
        ],
        "quick_wins": ["Добавить цены и сроки", "Показать кейсы клиентов"],
    }


async def add_service_setting(
    session: AsyncSession,
    settings: Settings,
    service: ServiceName,
    api_key: str = "sk-test-key",
    *,
    model: str | None = None,
) -> ServiceSetting:
    """Store an encrypted service key the way the settings API does."""
    cipher = SecretCipher(settings.secret_key.get_secret_value())
    row = ServiceSetting(
        service=service,
        api_key_encrypted=cipher.encrypt(api_key),
        model=model,
        enabled=True,
        extra={},
    )
    session.add(row)
    await session.commit()
    return row


async def seed_project(
    session: AsyncSession,
    name: str = "SEO-проект",
    *,
    queries: tuple[str, ...] = (QUERY_TEXT, SECOND_QUERY_TEXT),
    region: str = REGION_LABEL,
) -> Project:
    """Create a project with key queries directly through models."""
    project = Project(name=name, description="", region=region, city=region, language="ru")
    project.queries = [
        KeyQuery(text=text, position=index, is_main=index == 0) for index, text in enumerate(queries)
    ]
    session.add(project)
    await session.flush()
    project.main_query_id = project.queries[0].id
    await session.flush()
    await session.commit()
    return project


async def seed_run(
    session: AsyncSession,
    project: Project,
    *,
    status: RunStatus = RunStatus.SUCCESS,
    kind: RunKind = RunKind.RESEARCH,
    query_id: int | None = None,
    with_snapshot: bool = True,
    with_recommendation: bool = True,
    data: dict[str, Any] | None = None,
    force_refresh: bool = False,
) -> Run:
    """Create a run with its snapshot and recommendation."""
    finished = status not in (RunStatus.PENDING, RunStatus.RUNNING)
    stamp = datetime.now(tz=UTC)
    resolved_query_id = project.main_query_id if query_id is None else query_id
    run = Run(
        project_id=project.id,
        kind=kind,
        status=status,
        query_id=resolved_query_id,
        triggered_by=TriggeredBy.MCP,
        started_at=stamp,
        finished_at=stamp if finished else None,
        force_refresh=force_refresh,
    )
    session.add(run)
    await session.flush()
    if with_snapshot:
        snapshot = Snapshot(
            run_id=run.id,
            project_id=project.id,
            source_statuses={
                "serpapi": {"status": "success", "error": None, "items": 12, "duration_ms": 120},
                "keysso": {"status": "success", "error": None, "items": 6, "duration_ms": 250},
                "semrush": {"status": "disabled", "error": None, "items": 0, "duration_ms": None},
            },
            data=data if data is not None else snapshot_data(),
        )
        session.add(snapshot)
        await session.flush()
    if with_recommendation:
        session.add(
            Recommendation(
                run_id=run.id,
                project_id=project.id,
                query_id=resolved_query_id,
                model="deepseek-flash",
                prompt="prompt",
                status=RecommendationStatus.SUCCESS,
                payload=recommendation_payload(),
            )
        )
    await session.commit()
    return run


async def set_run_status(session: AsyncSession, run_id: int, status: RunStatus) -> None:
    """Move a run to another lifecycle state."""
    run = await session.get(Run, run_id)
    assert run is not None
    run.status = status
    if status in (RunStatus.SUCCESS, RunStatus.PARTIAL, RunStatus.ERROR):
        run.finished_at = datetime.now(tz=UTC)
    await session.commit()
