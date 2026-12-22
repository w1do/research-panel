"""Content brief tools: generation, listing, markdown and extended recommendations."""

from __future__ import annotations

import copy
from typing import Any

from research_panel.core.config import Settings
from research_panel.core.db import Database
from research_panel.models.enums import RecommendationStatus, ServiceName
from research_panel.models.recommendation import Recommendation
from research_panel.providers.base import CheckResult
from research_panel.services.brief import BriefService

from research_panel_mcp.tools.recommendations import _render_markdown
from tests.conftest import audit_entries, call_tool, mcp_client, text_of
from tests.fakes import FakeDispatcher
from tests.records import add_service_setting, seed_project, seed_run, snapshot_data
from tests.test_analysis import analysis_snapshot_data

BRIEF_PAYLOAD: dict[str, Any] = {
    "target_keyword": "пластиковые окна",
    "secondary_keywords": ["пластиковые окна цена", "окна пвх"],
    "long_tail_keywords": ["пластиковые окна под ключ недорого"],
    "search_intent": "commercial",
    "search_intent_reason": "Пользователь выбирает подрядчика и сравнивает цены.",
    "page_type": "service",
    "url_slug": "/uslugi/plastikovye-okna",
    "meta_title": "Пластиковые окна под ключ: цены и монтаж",
    "meta_description": "Установка пластиковых окон под ключ: замер, монтаж и гарантия.",
    "h1": "Пластиковые окна под ключ",
    "outline": [
        {
            "h2": "Цены",
            "h3": ["Стоимость окон"],
            "key_points": ["Пакеты услуг"],
            "keywords_to_use": ["пластиковые окна цена"],
            "word_count": 300,
        },
        {
            "h2": "Монтаж",
            "h3": [],
            "key_points": ["Этапы работ"],
            "keywords_to_use": [],
            "word_count": 350,
        },
        {"h2": "FAQ", "h3": [], "key_points": ["Частые вопросы"], "keywords_to_use": [], "word_count": 200},
    ],
    "total_word_count": 1800,
    "total_word_count_reason": "Средняя длина страниц топа — 1700–2000 слов.",
    "entities_and_topics": ["ПВХ", "стеклопакет"],
    "faq": [{"question": "Сколько стоит?", "answer_hint": "От 20 000 ₽."}],
    "competitor_analysis": [
        {
            "domain": "alpha1.ru",
            "position": 1,
            "covers": "цены",
            "weaknesses": "нет кейсов",
            "improvement": "показать кейсы",
        }
    ],
    "differentiation": ["Калькулятор цен"],
    "internal_links": [{"anchor": "монтаж окон", "target_hint": "/uslugi/montazh"}],
    "media_and_elements": ["Таблица цен"],
    "eeat_signals": ["Сертификаты"],
    "schema_markup": ["Service"],
    "checklist": ["Проверить title", "Добавить FAQ"],
}


class FakeLlm:
    """LLM stub returning a valid brief payload."""

    name = "fake-llm"

    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    async def complete(self, prompt: str, *, model: str) -> dict[str, Any]:
        return copy.deepcopy(self._payload)

    async def check_connection(self) -> CheckResult:
        return CheckResult(status="ok", message="ok")


def _brief_hook(settings: Settings, payload: dict[str, Any]) -> Any:
    async def hook(brief_id: int) -> None:
        handle = Database.create(settings.database_url)
        try:
            async with handle.session() as db:
                await BriefService(db, settings).generate(brief_id, llm=FakeLlm(payload))
        finally:
            await handle.dispose()

    return hook


async def _seed_analysis_run(
    database: Database,
    settings: Settings,
    *,
    with_llm: bool = True,
    with_snapshot: bool = True,
) -> int:
    async with database.session() as db:
        project = await seed_project(db, "Брифы", queries=("пластиковые окна",))
        run = await seed_run(
            db,
            project,
            with_recommendation=False,
            with_snapshot=with_snapshot,
            data=analysis_snapshot_data() if with_snapshot else None,
        )
        if with_llm:
            await add_service_setting(db, settings, ServiceName.LLM)
        return run.id


async def test_generate_content_brief_dispatches_pending(
    server_url: str,
    database: Database,
    backend_settings: Settings,
    fake_dispatcher: FakeDispatcher,
) -> None:
    run_id = await _seed_analysis_run(database, backend_settings)
    async with mcp_client(server_url) as session:
        analysis = await call_tool(session, "get_run_analysis", {"run_id": run_id})
        brief = await call_tool(session, "generate_content_brief", {"run_id": run_id})

    first_cluster = analysis["clusters"][0]
    assert brief["status"] == "pending"
    assert brief["run_id"] == run_id
    assert brief["cluster_id"] == first_cluster["id"]
    assert brief["target_keyword"] == first_cluster["main_keyword"]
    assert brief["page_type"] == first_cluster["page_type"]
    assert brief["payload"] is None
    assert brief["timed_out"] is False
    assert fake_dispatcher.dispatched_briefs == [brief["id"]]
    entries = await audit_entries(database)
    assert entries[-1] == {
        "actor": "mcp",
        "action": "brief.create",
        "entity": "content_brief",
        "entity_id": brief["id"],
    }


async def test_generate_content_brief_accepts_keyword_page_type_and_model(
    server_url: str,
    database: Database,
    backend_settings: Settings,
) -> None:
    run_id = await _seed_analysis_run(database, backend_settings)
    async with mcp_client(server_url) as session:
        analysis = await call_tool(session, "get_run_analysis", {"run_id": run_id})
        brief = await call_tool(
            session,
            "generate_content_brief",
            {
                "run_id": run_id,
                "keyword": "пластиковые окна цена",
                "page_type": "article",
                "model": "custom-model",
            },
        )

    target_cluster = next(
        cluster
        for cluster in analysis["clusters"]
        if any(item["keyword"] == "пластиковые окна цена" for item in cluster["keywords"])
    )
    assert brief["target_keyword"] == "пластиковые окна цена"
    assert brief["page_type"] == "article"
    assert brief["model"] == "custom-model"
    assert brief["cluster_id"] == target_cluster["id"]


async def test_generate_content_brief_unknown_cluster(
    server_url: str,
    database: Database,
    backend_settings: Settings,
) -> None:
    run_id = await _seed_analysis_run(database, backend_settings)
    async with mcp_client(server_url) as session:
        result = await session.call_tool(
            "generate_content_brief",
            {"run_id": run_id, "cluster_id": "cluster-404"},
        )

    assert result.isError
    text = text_of(result)
    assert "not_found:" in text
    assert "Кластер cluster-404 не найден" in text


async def test_generate_content_brief_accepts_target_url(
    server_url: str,
    database: Database,
    backend_settings: Settings,
) -> None:
    run_id = await _seed_analysis_run(database, backend_settings)
    async with mcp_client(server_url) as session:
        brief = await call_tool(
            session,
            "generate_content_brief",
            {
                "run_id": run_id,
                "target_url": "https://own.ru/uslugi/okna",
            },
        )
        invalid = await session.call_tool(
            "generate_content_brief",
            {
                "run_id": run_id,
                "target_url": "/okna",
            },
        )

    assert brief["status"] == "pending"
    assert invalid.isError
    assert "validation_failed:" in text_of(invalid)


async def test_generate_content_brief_requires_snapshot(
    server_url: str,
    database: Database,
    backend_settings: Settings,
) -> None:
    run_id = await _seed_analysis_run(database, backend_settings, with_snapshot=False)
    async with mcp_client(server_url) as session:
        result = await session.call_tool("generate_content_brief", {"run_id": run_id})

    assert result.isError
    assert "snapshot_not_found:" in text_of(result)


async def test_generate_content_brief_requires_llm(
    server_url: str,
    database: Database,
    backend_settings: Settings,
) -> None:
    run_id = await _seed_analysis_run(database, backend_settings, with_llm=False)
    async with mcp_client(server_url) as session:
        result = await session.call_tool("generate_content_brief", {"run_id": run_id})

    assert result.isError
    assert "llm_not_configured:" in text_of(result)


async def test_generate_content_brief_waits_for_finished_brief(
    server_url: str,
    database: Database,
    backend_settings: Settings,
    fake_dispatcher: FakeDispatcher,
) -> None:
    run_id = await _seed_analysis_run(database, backend_settings)
    fake_dispatcher.brief_hook = _brief_hook(backend_settings, BRIEF_PAYLOAD)
    async with mcp_client(server_url) as session:
        brief = await call_tool(
            session,
            "generate_content_brief",
            {"run_id": run_id, "wait": True, "timeout_seconds": 10},
        )

    assert brief["status"] == "success"
    assert brief["timed_out"] is False
    assert brief["payload"]["target_keyword"] == "пластиковые окна"
    assert brief["payload"]["meta_title"] == BRIEF_PAYLOAD["meta_title"]


async def test_generate_content_brief_wait_times_out(
    server_url: str,
    database: Database,
    backend_settings: Settings,
) -> None:
    run_id = await _seed_analysis_run(database, backend_settings)
    async with mcp_client(server_url) as session:
        brief = await call_tool(
            session,
            "generate_content_brief",
            {"run_id": run_id, "wait": True, "timeout_seconds": 1},
        )

    assert brief["status"] == "pending"
    assert brief["timed_out"] is True
    assert brief["payload"] is None


async def test_list_content_briefs_returns_summaries(
    server_url: str,
    database: Database,
    backend_settings: Settings,
) -> None:
    run_id = await _seed_analysis_run(database, backend_settings)
    async with mcp_client(server_url) as session:
        first = await call_tool(
            session,
            "generate_content_brief",
            {"run_id": run_id, "keyword": "пластиковые окна"},
        )
        second = await call_tool(
            session,
            "generate_content_brief",
            {"run_id": run_id, "keyword": "пластиковые окна цена"},
        )
        briefs = await call_tool(session, "list_content_briefs", {"run_id": run_id})
        limited = await call_tool(
            session,
            "list_content_briefs",
            {"run_id": run_id, "limit": 1},
        )
        unknown = await session.call_tool("list_content_briefs", {"run_id": 999_999})

    assert [item["id"] for item in briefs] == [second["id"], first["id"]]
    assert all("payload" not in item for item in briefs)
    assert all(item["status"] == "pending" for item in briefs)
    assert [item["id"] for item in limited] == [second["id"]]
    assert unknown.isError
    assert "not_found:" in text_of(unknown)


async def test_get_content_brief_json_and_markdown(
    server_url: str,
    database: Database,
    backend_settings: Settings,
    fake_dispatcher: FakeDispatcher,
) -> None:
    run_id = await _seed_analysis_run(database, backend_settings)
    fake_dispatcher.brief_hook = _brief_hook(backend_settings, BRIEF_PAYLOAD)
    async with mcp_client(server_url) as session:
        created = await call_tool(
            session,
            "generate_content_brief",
            {"run_id": run_id, "wait": True, "timeout_seconds": 10},
        )
        full = await call_tool(session, "get_content_brief", {"brief_id": created["id"]})
        markdown = await call_tool(
            session,
            "get_content_brief",
            {"brief_id": created["id"], "format": "markdown"},
        )
        unknown = await session.call_tool("get_content_brief", {"brief_id": 999_999})

    assert full["status"] == "success"
    assert full["payload"]["h1"] == BRIEF_PAYLOAD["h1"]
    assert full["payload"]["outline"][0]["h2"] == "Цены"
    assert isinstance(markdown, str)
    assert markdown.startswith("# Контент-бриф")
    assert "Пластиковые окна под ключ" in markdown
    assert "**Meta title:** Пластиковые окна под ключ: цены и монтаж" in markdown
    assert "## Структура" in markdown
    assert "### Цены" in markdown
    assert "## FAQ" in markdown
    assert "alpha1.ru" in markdown
    assert "- Проверить title" in markdown
    assert unknown.isError
    assert "not_found:" in text_of(unknown)


async def test_get_content_brief_markdown_for_pending(
    server_url: str,
    database: Database,
    backend_settings: Settings,
) -> None:
    run_id = await _seed_analysis_run(database, backend_settings)
    async with mcp_client(server_url) as session:
        created = await call_tool(session, "generate_content_brief", {"run_id": run_id})
        markdown = await call_tool(
            session,
            "get_content_brief",
            {"brief_id": created["id"], "format": "markdown"},
        )

    assert isinstance(markdown, str)
    assert markdown.startswith("# Контент-бриф")
    assert "**Статус:** pending" in markdown
    assert "Бриф ещё не готов." in markdown


async def test_recommendation_output_has_extended_fields(
    server_url: str,
    database: Database,
) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Расширенная рекомендация")
        run = await seed_run(db, project, data=snapshot_data())
        run_id = run.id
    async with mcp_client(server_url) as session:
        recommendation = await call_tool(session, "get_recommendation", {"run_id": run_id})
        report = await call_tool(session, "get_research_report", {"run_id": run_id})

    assert recommendation["error_code"] is None
    assert recommendation["keyword_strategy"]["primary"] == "seo продвижение"
    assert recommendation["cluster_plan"][0]["cluster_id"] == "cluster-1"
    assert recommendation["quick_wins"] == ["Добавить цены и сроки", "Показать кейсы клиентов"]
    assert recommendation["competitor_insights"][0]["take"] == "структура кейсов с цифрами"
    assert recommendation["competitor_insights"][0]["avoid"] == "перегруженное меню"

    report_recommendation = report["recommendation"]
    assert report_recommendation["error_code"] is None
    assert report_recommendation["keyword_strategy"]["primary"] == "seo продвижение"
    assert report_recommendation["cluster_plan"][0]["target_url_hint"] == "/uslugi/seo"
    assert report_recommendation["quick_wins"] == ["Добавить цены и сроки", "Показать кейсы клиентов"]
    assert report_recommendation["opportunity_plan"] == []


async def test_recommendation_markdown_renders_plan(server_url: str, database: Database) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Markdown рекомендации")
        run = await seed_run(db, project, data=snapshot_data())
        run_id = run.id
    async with mcp_client(server_url) as session:
        markdown = await call_tool(
            session,
            "get_recommendation",
            {"run_id": run_id, "format": "markdown"},
        )

    assert isinstance(markdown, str)
    assert markdown.startswith("# Рекомендация")
    assert "**Title:** SEO-продвижение под ключ" in markdown
    assert "## Ключевая стратегия" in markdown
    assert "## План страниц" in markdown
    assert "## Быстрые улучшения" in markdown
    assert "## Конкуренты" in markdown


def test_recommendation_markdown_includes_opportunity_plan() -> None:
    dumped: dict[str, Any] = {
        "status": "success",
        "model": "fake-model",
        "title": "SEO-продвижение",
        "keyword_strategy": {
            "primary": "seo продвижение",
            "secondary": [],
            "long_tail": [],
            "excluded": [],
        },
        "cluster_plan": [],
        "quick_wins": [],
        "competitor_insights": [],
        "content_plan": None,
        "opportunity_plan": [
            {
                "keyword": "seo продвижение рассрочка",
                "volume": 1200,
                "difficulty": 30,
                "action": "new_page",
                "target_cluster_id": "cluster-1",
                "rationale": "Спрос есть, страницы нет.",
            }
        ],
    }

    markdown = _render_markdown(dumped)

    assert "## Свободный спрос" in markdown
    assert "seo продвижение рассрочка (объём 1200, сложность 30): new_page → кластер cluster-1" in markdown


async def test_recommendation_error_code_is_returned(server_url: str, database: Database) -> None:
    async with database.session() as db:
        project = await seed_project(db, "Ошибка рекомендации")
        run = await seed_run(db, project, with_recommendation=False)
        db.add(
            Recommendation(
                run_id=run.id,
                project_id=project.id,
                query_id=run.query_id,
                model="fake-model",
                prompt="prompt",
                status=RecommendationStatus.ERROR,
                error="invalid_response: модель вернула неверную схему",
                error_code="invalid_response",
                payload={},
            )
        )
        await db.commit()
        run_id = run.id
    async with mcp_client(server_url) as session:
        recommendation = await call_tool(session, "get_recommendation", {"run_id": run_id})

    assert recommendation["status"] == "error"
    assert recommendation["error_code"] == "invalid_response"
    assert recommendation["title"] is None
    assert "invalid_response" in recommendation["error"]
