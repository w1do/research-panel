"""Keyword analysis tools: full analysis, gaps and clusters."""

from __future__ import annotations

import copy
from typing import Any

from mcp import ClientSession
from research_panel.core.db import Database
from research_panel.services.run_views import to_run_analysis

from tests.conftest import call_tool, mcp_client, text_of
from tests.records import seed_project, seed_run, snapshot_data


def analysis_snapshot_data() -> dict[str, Any]:
    """Snapshot with enough related keywords for gaps and clusters."""
    data = copy.deepcopy(snapshot_data())
    data["params"]["query"] = "пластиковые окна"
    data["own"]["domain"] = "own.ru"
    data["own"]["keywords"] = [
        {
            "keyword": "пластиковые окна",
            "position": 14,
            "volume": 12000,
            "url": "https://own.ru",
            "source": "keysso",
        },
        {
            "keyword": "монтаж пластиковых окон",
            "position": 8,
            "volume": 2100,
            "url": "https://own.ru/montazh",
            "source": "keysso",
        },
    ]
    data["keywords_union"] = [
        {
            "keyword": "пластиковые окна",
            "volume": 12000,
            "competitors_count": 2,
            "best_position": 3,
            "covered_by": [
                {"domain": "alpha1.ru", "position": 3},
                {"domain": "beta.ru", "position": 5},
            ],
        },
        {
            "keyword": "пластиковые окна цена",
            "volume": 5400,
            "competitors_count": 2,
            "best_position": 2,
            "covered_by": [
                {"domain": "alpha1.ru", "position": 7},
                {"domain": "beta.ru", "position": 2},
            ],
        },
        {
            "keyword": "купить пластиковые окна",
            "volume": 3200,
            "competitors_count": 1,
            "best_position": 4,
            "covered_by": [{"domain": "alpha1.ru", "position": 4}],
        },
        {
            "keyword": "монтаж пластиковых окон",
            "volume": 2100,
            "competitors_count": 2,
            "best_position": 6,
            "covered_by": [
                {"domain": "alpha1.ru", "position": 9},
                {"domain": "beta.ru", "position": 6},
            ],
        },
        {
            "keyword": "сколько стоят пластиковые окна",
            "volume": 900,
            "competitors_count": 1,
            "best_position": 8,
            "covered_by": [{"domain": "alpha1.ru", "position": 8}],
        },
        {
            "keyword": "пластиковые окна официальный сайт",
            "volume": 400,
            "competitors_count": 1,
            "best_position": 1,
            "covered_by": [{"domain": "beta.ru", "position": 1}],
        },
        {
            "keyword": "пластиковые окна под ключ недорого",
            "volume": 120,
            "competitors_count": 1,
            "best_position": 10,
            "covered_by": [{"domain": "alpha1.ru", "position": 10}],
        },
        {
            "keyword": "пластиковые окна рассрочка",
            "volume": 1200,
            "competitors_count": 0,
            "best_position": None,
            "covered_by": [],
        },
        {
            "keyword": "пластиковые окна в кредит",
            "volume": 300,
            "competitors_count": 0,
            "best_position": None,
            "covered_by": [],
        },
    ]
    data["missed"] = [
        {
            "keyword": "окна пвх",
            "volume": 8000,
            "source": "keysso",
            "covered_by": ["alpha1.ru"],
            "kind": "gap",
        },
    ]
    data["demand"] = [
        {"keyword": "пластиковые окна рассрочка", "source": "semrush_fullsearch"},
        {"keyword": "пластиковые окна в кредит", "source": "serp_paa"},
    ]
    data["pipeline"] = [
        {
            "name": "demand",
            "source": "semrush+keysso",
            "status": "success",
            "items": 10,
            "duration_ms": 100,
            "notes": "сиды: пластиковые окна",
        },
        {
            "name": "serp",
            "source": "serpapi",
            "status": "success",
            "items": 12,
            "duration_ms": 200,
            "notes": None,
        },
        {
            "name": "competitors",
            "source": "keysso+semrush",
            "status": "empty",
            "items": 0,
            "duration_ms": 50,
            "notes": None,
        },
        {
            "name": "final",
            "source": "internal",
            "status": "success",
            "items": 1,
            "duration_ms": 5,
            "notes": None,
        },
    ]
    return data


async def _seed_analysis_run(database: Database) -> tuple[int, int]:
    async with database.session() as db:
        project = await seed_project(db, "Анализ ключей", queries=("пластиковые окна",))
        run = await seed_run(
            db,
            project,
            with_recommendation=False,
            data=analysis_snapshot_data(),
        )
        return project.id, run.id


async def _full_analysis(session: ClientSession, run_id: int) -> dict[str, Any]:
    analysis = await call_tool(session, "get_run_analysis", {"run_id": run_id})
    assert isinstance(analysis, dict)
    return analysis


async def test_get_run_analysis_returns_all_sections(
    server_url: str,
    database: Database,
) -> None:
    _, run_id = await _seed_analysis_run(database)
    async with mcp_client(server_url) as session:
        analysis = await _full_analysis(session, run_id)

    assert analysis["run_id"] == run_id
    assert analysis["query"] == "пластиковые окна"
    assert analysis["own_domain"] == "own.ru"
    assert analysis["competitors"] == ["alpha1.ru", "beta.ru"]
    assert analysis["keywords"]
    assert analysis["gaps"]
    assert analysis["clusters"]
    assert analysis["summary"]["total_keywords"] == len(analysis["keywords"])
    assert analysis["summary"]["gaps_count"] == len(analysis["gaps"])
    assert analysis["summary"]["clusters_count"] == len(analysis["clusters"])
    assert isinstance(analysis["summary"]["excluded_by_reason"], dict)
    assert sum(analysis["summary"]["excluded_by_reason"].values()) == analysis["summary"]["excluded_count"]
    assert analysis["serp_patterns"]["top_size"] == 10
    assert analysis["coverage_matrix"]["domains"] == ["alpha1.ru", "beta.ru"]
    assert len(analysis["coverage_matrix"]["rows"]) == len(analysis["keywords"])
    assert analysis["quick_wins"] == []
    assert analysis["truncated"] == {}


async def test_get_run_analysis_includes_quick_wins_from_saved_changes(
    server_url: str,
    database: Database,
) -> None:
    from datetime import UTC, datetime

    from research_panel.models.semrush import SemrushInsight

    project_id, run_id = await _seed_analysis_run(database)
    async with database.session() as db:
        await db.merge(
            SemrushInsight(
                project_id=project_id,
                kind="changes_keywords",
                subject="own.ru",
                payload={
                    "kind": "keywords",
                    "domain": "own.ru",
                    "month": "2026-12",
                    "limit": 100,
                    "offset": 0,
                    "items": [
                        {
                            "keyword": "пластиковые окна",
                            "url": "https://own.ru/okna",
                            "position": 12,
                            "position_previous": 18,
                            "change": "rise",
                        },
                        {
                            "keyword": "монтаж пластиковых окон",
                            "url": "https://own.ru/montazh",
                            "position": 9,
                            "position_previous": None,
                            "change": "new",
                        },
                    ],
                },
                fetched_at=datetime.now(tz=UTC),
            )
        )
        await db.commit()
    async with mcp_client(server_url) as session:
        result = await call_tool(
            session,
            "get_run_analysis",
            {"run_id": run_id, "sections": ["quick_wins"]},
        )

    assert "keywords" not in result
    assert [item["keyword"] for item in result["quick_wins"]] == [
        "пластиковые окна",
        "монтаж пластиковых окон",
    ]
    assert result["quick_wins"][0]["position"] == 12
    assert result["quick_wins"][0]["url"] == "https://own.ru/okna"


async def test_get_run_analysis_selects_sections_and_limits_rows(
    server_url: str,
    database: Database,
) -> None:
    _, run_id = await _seed_analysis_run(database)
    async with mcp_client(server_url) as session:
        full = await _full_analysis(session, run_id)
        scoped = await call_tool(
            session,
            "get_run_analysis",
            {"run_id": run_id, "sections": ["keywords", "summary"], "limit": 2},
        )
        matrix = await call_tool(
            session,
            "get_run_analysis",
            {"run_id": run_id, "sections": ["coverage_matrix"], "limit": 2},
        )
        clusters = await call_tool(
            session,
            "get_run_analysis",
            {"run_id": run_id, "sections": ["clusters"], "limit": 2},
        )

    assert "gaps" not in scoped
    assert "clusters" not in scoped
    assert len(scoped["keywords"]) == 2
    assert scoped["truncated"]["keywords"] == len(full["keywords"]) - 2
    assert scoped["summary"] == full["summary"]

    assert len(matrix["coverage_matrix"]["rows"]) == 2
    assert len(matrix["coverage_matrix"]["keywords"]) == 2
    assert matrix["truncated"]["coverage_rows"] == len(full["coverage_matrix"]["rows"]) - 2

    assert len(clusters["clusters"]) == 2
    expected_cluster_keywords = sum(max(0, len(cluster["keywords"]) - 2) for cluster in full["clusters"][:2])
    assert clusters["truncated"].get("cluster_keywords", 0) == expected_cluster_keywords
    assert all(len(cluster["keywords"]) <= 2 for cluster in clusters["clusters"])


async def test_get_run_analysis_rejects_unknown_section(
    server_url: str,
    database: Database,
) -> None:
    _, run_id = await _seed_analysis_run(database)
    async with mcp_client(server_url) as session:
        result = await session.call_tool(
            "get_run_analysis",
            {"run_id": run_id, "sections": ["keywords", "bogus"]},
        )

    assert result.isError
    assert "validation_failed:" in text_of(result)


async def test_get_run_analysis_unknown_run(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        result = await session.call_tool("get_run_analysis", {"run_id": 999_999})

    assert result.isError
    assert "not_found:" in text_of(result)


async def test_list_keyword_gaps_filters_and_limits(
    server_url: str,
    database: Database,
) -> None:
    _, run_id = await _seed_analysis_run(database)
    async with mcp_client(server_url) as session:
        full = await _full_analysis(session, run_id)
        all_gaps = await call_tool(session, "list_keyword_gaps", {"run_id": run_id})
        limited = await call_tool(session, "list_keyword_gaps", {"run_id": run_id, "limit": 2})
        first = full["gaps"][0]
        intent_by_keyword = {item["keyword"]: item["intent"] for item in full["keywords"]}
        filtered = await call_tool(
            session,
            "list_keyword_gaps",
            {
                "run_id": run_id,
                "priority": first["priority"],
                "gap_type": first["gap_type"],
                "intent": intent_by_keyword[first["keyword"]],
            },
        )
        limited_filtered = await call_tool(
            session,
            "list_keyword_gaps",
            {
                "run_id": run_id,
                "priority": first["priority"],
                "gap_type": first["gap_type"],
                "intent": intent_by_keyword[first["keyword"]],
                "limit": 1,
            },
        )
        unused_priority = next(
            value for value in ("low", "medium", "high") if value not in {g["priority"] for g in full["gaps"]}
        )
        empty = await call_tool(
            session,
            "list_keyword_gaps",
            {"run_id": run_id, "priority": unused_priority},
        )

    assert all_gaps["total"] == len(full["gaps"])
    assert all_gaps["items"] == full["gaps"]
    assert limited["total"] == len(full["gaps"])
    assert len(limited["items"]) == 2
    assert filtered["total"] >= 1
    assert first["keyword"] in {item["keyword"] for item in filtered["items"]}
    assert all(
        item["priority"] == first["priority"]
        and item["gap_type"] == first["gap_type"]
        and intent_by_keyword[item["keyword"]] == intent_by_keyword[first["keyword"]]
        for item in filtered["items"]
    )
    assert len(limited_filtered["items"]) == 1
    assert limited_filtered["total"] == filtered["total"]
    assert empty["total"] == 0
    assert empty["items"] == []


async def test_list_keyword_gaps_unknown_run(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        result = await session.call_tool("list_keyword_gaps", {"run_id": 999_999})

    assert result.isError
    assert "not_found:" in text_of(result)


async def test_list_keyword_clusters_filters_and_limits(
    server_url: str,
    database: Database,
) -> None:
    _, run_id = await _seed_analysis_run(database)
    async with mcp_client(server_url) as session:
        full = await _full_analysis(session, run_id)
        all_clusters = await call_tool(session, "list_keyword_clusters", {"run_id": run_id})
        limited = await call_tool(session, "list_keyword_clusters", {"run_id": run_id, "limit": 1})
        page_type = full["clusters"][0]["page_type"]
        filtered = await call_tool(
            session,
            "list_keyword_clusters",
            {"run_id": run_id, "page_type": page_type, "min_priority": 0.0},
        )
        high_priority = await call_tool(
            session,
            "list_keyword_clusters",
            {"run_id": run_id, "min_priority": 100.0},
        )

    assert all_clusters["total"] == len(full["clusters"])
    assert all_clusters["items"] == full["clusters"]
    assert len(limited["items"]) == 1
    assert limited["total"] == len(full["clusters"])
    assert filtered["total"] >= 1
    assert all(item["page_type"] == page_type for item in filtered["items"])
    assert filtered["total"] == sum(1 for cluster in full["clusters"] if cluster["page_type"] == page_type)
    assert high_priority["total"] == 0
    assert high_priority["items"] == []


async def test_list_keyword_clusters_unknown_run(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        result = await session.call_tool("list_keyword_clusters", {"run_id": 999_999})

    assert result.isError
    assert "not_found:" in text_of(result)


async def test_analysis_tools_validate_limits(server_url: str, database: Database) -> None:
    _, run_id = await _seed_analysis_run(database)
    async with mcp_client(server_url) as session:
        analysis = await session.call_tool(
            "get_run_analysis",
            {"run_id": run_id, "limit": 0},
        )
        gaps = await session.call_tool(
            "list_keyword_gaps",
            {"run_id": run_id, "limit": 0},
        )
        clusters = await session.call_tool(
            "list_keyword_clusters",
            {"run_id": run_id, "limit": 0},
        )
        min_priority = await session.call_tool(
            "list_keyword_clusters",
            {"run_id": run_id, "min_priority": 101.0},
        )

    for result in (analysis, gaps, clusters, min_priority):
        assert result.isError


async def test_get_run_analysis_includes_opportunities_and_pipeline(
    server_url: str,
    database: Database,
) -> None:
    _, run_id = await _seed_analysis_run(database)
    async with mcp_client(server_url) as session:
        full = await _full_analysis(session, run_id)

    assert full["opportunities"]
    assert full["summary"]["untapped_count"] == len(full["opportunities"])
    assert [stage["name"] for stage in full["pipeline"]] == ["demand", "serp", "competitors", "final"]
    assert full["pipeline"][0]["source"] == "semrush+keysso"
    assert full["pipeline"][2]["status"] == "empty"


async def test_get_run_analysis_limits_opportunities_and_pipeline(
    server_url: str,
    database: Database,
) -> None:
    _, run_id = await _seed_analysis_run(database)
    async with mcp_client(server_url) as session:
        full = await _full_analysis(session, run_id)
        scoped = await call_tool(
            session,
            "get_run_analysis",
            {
                "run_id": run_id,
                "sections": ["opportunities", "pipeline"],
                "limit": 1,
            },
        )

    assert "keywords" not in scoped
    assert len(scoped["opportunities"]) == 1
    assert scoped["truncated"]["opportunities"] == len(full["opportunities"]) - 1
    assert len(scoped["pipeline"]) == 1
    assert scoped["truncated"]["pipeline"] == len(full["pipeline"]) - 1


async def test_get_run_opportunities_sorts_and_filters(
    server_url: str,
    database: Database,
) -> None:
    _, run_id = await _seed_analysis_run(database)
    async with mcp_client(server_url) as session:
        full = await _full_analysis(session, run_id)
        opportunities = await call_tool(session, "get_run_opportunities", {"run_id": run_id})
        limited = await call_tool(
            session,
            "get_run_opportunities",
            {"run_id": run_id, "limit": 1},
        )
        first = full["opportunities"][0]
        by_volume = await call_tool(
            session,
            "get_run_opportunities",
            {"run_id": run_id, "min_volume": first["volume"]},
        )
        by_intent = await call_tool(
            session,
            "get_run_opportunities",
            {"run_id": run_id, "intent": first["intent"]},
        )

    assert opportunities["total"] == len(full["opportunities"])
    scores = [item["priority_score"] for item in opportunities["items"]]
    assert scores == sorted(scores, reverse=True)
    assert all(item["keyword"] and item["reason"] for item in opportunities["items"])
    assert limited["total"] == len(full["opportunities"])
    assert len(limited["items"]) == 1
    assert all(item["volume"] >= first["volume"] for item in by_volume["items"])
    assert all(item["intent"] == first["intent"] for item in by_intent["items"])
    assert first["keyword"] in {item["keyword"] for item in by_intent["items"]}


async def test_get_run_opportunities_unknown_run(server_url: str) -> None:
    async with mcp_client(server_url) as session:
        result = await session.call_tool("get_run_opportunities", {"run_id": 999_999})

    assert result.isError
    assert "not_found:" in text_of(result)


async def test_get_run_opportunities_validates_filters(
    server_url: str,
    database: Database,
) -> None:
    _, run_id = await _seed_analysis_run(database)
    async with mcp_client(server_url) as session:
        empty_limit = await session.call_tool(
            "get_run_opportunities",
            {"run_id": run_id, "limit": 0},
        )
        negative_volume = await session.call_tool(
            "get_run_opportunities",
            {"run_id": run_id, "min_volume": -1},
        )

    assert empty_limit.isError
    assert negative_volume.isError


async def test_get_run_analysis_passes_excluded_by_reason(
    server_url: str,
    database: Database,
) -> None:
    analysis_payload = to_run_analysis(analysis_snapshot_data()).model_dump(mode="json")
    expected = {
        "single_competitor_noise": 5,
        "off_topic": 3,
        "navigational_brand": 2,
        "ambiguous_stem": 1,
    }
    analysis_payload["summary"]["excluded_by_reason"] = expected
    data = analysis_snapshot_data()
    data["analysis"] = analysis_payload
    async with database.session() as db:
        project = await seed_project(db, "Отсев ключей", queries=("пластиковые окна",))
        run = await seed_run(db, project, with_recommendation=False, data=data)
        run_id = run.id
    async with mcp_client(server_url) as session:
        summary_only = await call_tool(
            session,
            "get_run_analysis",
            {"run_id": run_id, "sections": ["summary"]},
        )

    assert "keywords" not in summary_only
    assert summary_only["summary"]["excluded_by_reason"] == expected
    assert summary_only["summary"]["excluded_count"] == analysis_payload["summary"]["excluded_count"]
