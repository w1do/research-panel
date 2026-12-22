from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import CursorResult, delete, select
from sqlalchemy.dialects.postgresql import insert

from research_panel.models.semrush import (
    DomainBacklink,
    DomainMetricMonthly,
    KeywordMetric,
    SemrushInsight,
)
from research_panel.repositories.base import BaseRepository


class KeywordMetricRepository(BaseRepository):
    async def get(self, project_id: int, keyword_norm: str, month: str) -> KeywordMetric | None:
        result = await self._session.execute(
            select(KeywordMetric).where(
                KeywordMetric.project_id == project_id,
                KeywordMetric.keyword_norm == keyword_norm,
                KeywordMetric.month == month,
            )
        )
        return result.scalar_one_or_none()

    async def upsert(self, row: KeywordMetric) -> KeywordMetric:
        values: dict[str, Any] = {
            "project_id": row.project_id,
            "keyword": row.keyword,
            "keyword_norm": row.keyword_norm,
            "month": row.month,
            "search_volume": row.search_volume,
            "cpc": row.cpc,
            "keyword_difficulty": row.keyword_difficulty,
            "competitive_density": row.competitive_density,
            "intents": list(row.intents or []),
            "trends": list(row.trends or []),
            "serp_features": list(row.serp_features or []),
            "source": row.source or "semrush",
            "fetched_at": row.fetched_at or datetime.now(tz=UTC),
        }
        base = insert(KeywordMetric).values(**values)
        update_values = {
            key: getattr(base.excluded, key)
            for key in values
            if key not in {"project_id", "keyword_norm", "month"}
        }
        statement = base.on_conflict_do_update(
            index_elements=["project_id", "keyword_norm", "month"],
            set_=update_values,
        ).returning(KeywordMetric)
        result = await self._session.execute(statement)
        await self._session.flush()
        return result.scalar_one()

    async def list_by_project(
        self,
        project_id: int,
        *,
        keyword_norms: Sequence[str] | None = None,
        month: str | None = None,
    ) -> Sequence[KeywordMetric]:
        query = select(KeywordMetric).where(KeywordMetric.project_id == project_id)
        if keyword_norms:
            query = query.where(KeywordMetric.keyword_norm.in_(list(keyword_norms)))
        if month is not None:
            query = query.where(KeywordMetric.month == month)
        result = await self._session.execute(query.order_by(KeywordMetric.id))
        return result.scalars().all()

    async def delete_stale(self, before: datetime) -> int:
        result = await self._session.execute(delete(KeywordMetric).where(KeywordMetric.fetched_at < before))
        return int(cast(CursorResult[Any], result).rowcount or 0)


class DomainMetricRepository(BaseRepository):
    async def get(self, project_id: int, domain: str, month: str) -> DomainMetricMonthly | None:
        result = await self._session.execute(
            select(DomainMetricMonthly).where(
                DomainMetricMonthly.project_id == project_id,
                DomainMetricMonthly.domain == domain,
                DomainMetricMonthly.month == month,
            )
        )
        return result.scalar_one_or_none()

    async def upsert(self, row: DomainMetricMonthly) -> DomainMetricMonthly:
        values: dict[str, Any] = {
            "project_id": row.project_id,
            "domain": row.domain,
            "month": row.month,
            "rank": row.rank,
            "organic_positions": row.organic_positions,
            "organic_traffic": row.organic_traffic,
            "positions_top3": row.positions_top3,
            "positions_top4_10": row.positions_top4_10,
            "positions_top11_20": row.positions_top11_20,
            "new_keywords": row.new_keywords,
            "lost_keywords": row.lost_keywords,
            "branded_traffic": row.branded_traffic,
            "fetched_at": row.fetched_at or datetime.now(tz=UTC),
        }
        base = insert(DomainMetricMonthly).values(**values)
        update_values = {
            key: getattr(base.excluded, key) for key in values if key not in {"project_id", "domain", "month"}
        }
        statement = base.on_conflict_do_update(
            index_elements=["project_id", "domain", "month"],
            set_=update_values,
        ).returning(DomainMetricMonthly)
        result = await self._session.execute(statement)
        await self._session.flush()
        return result.scalar_one()

    async def list_by_domain(
        self,
        project_id: int,
        domain: str,
        *,
        months: Sequence[str] | None = None,
    ) -> Sequence[DomainMetricMonthly]:
        query = select(DomainMetricMonthly).where(
            DomainMetricMonthly.project_id == project_id,
            DomainMetricMonthly.domain == domain,
        )
        if months:
            query = query.where(DomainMetricMonthly.month.in_(list(months)))
        result = await self._session.execute(query.order_by(DomainMetricMonthly.month))
        return result.scalars().all()

    async def latest_by_domains(
        self,
        project_id: int,
        domains: Sequence[str],
    ) -> dict[str, DomainMetricMonthly]:
        if not domains:
            return {}
        result = await self._session.execute(
            select(DomainMetricMonthly)
            .where(
                DomainMetricMonthly.project_id == project_id,
                DomainMetricMonthly.domain.in_(list(domains)),
            )
            .order_by(DomainMetricMonthly.domain, DomainMetricMonthly.month)
        )
        latest: dict[str, DomainMetricMonthly] = {}
        for row in result.scalars().all():
            latest[row.domain] = row
        return latest

    async def delete_stale(self, before: datetime) -> int:
        result = await self._session.execute(
            delete(DomainMetricMonthly).where(DomainMetricMonthly.fetched_at < before)
        )
        return int(cast(CursorResult[Any], result).rowcount or 0)


class DomainBacklinkRepository(BaseRepository):
    async def get(self, project_id: int, domain: str) -> DomainBacklink | None:
        result = await self._session.execute(
            select(DomainBacklink).where(
                DomainBacklink.project_id == project_id,
                DomainBacklink.domain == domain,
            )
        )
        return result.scalar_one_or_none()

    async def list_by_domains(self, project_id: int, domains: Sequence[str]) -> Sequence[DomainBacklink]:
        if not domains:
            return []
        result = await self._session.execute(
            select(DomainBacklink).where(
                DomainBacklink.project_id == project_id,
                DomainBacklink.domain.in_(list(domains)),
            )
        )
        return result.scalars().all()

    async def upsert(self, row: DomainBacklink) -> DomainBacklink:
        values: dict[str, Any] = {
            "project_id": row.project_id,
            "domain": row.domain,
            "score": row.score,
            "backlinks_count": row.backlinks_count,
            "domains_count": row.domains_count,
            "follows": row.follows,
            "nofollows": row.nofollows,
            "new_backlinks": row.new_backlinks,
            "lost_backlinks": row.lost_backlinks,
            "fetched_at": row.fetched_at or datetime.now(tz=UTC),
        }
        base = insert(DomainBacklink).values(**values)
        update_values = {
            key: getattr(base.excluded, key) for key in values if key not in {"project_id", "domain"}
        }
        statement = base.on_conflict_do_update(
            index_elements=["project_id", "domain"],
            set_=update_values,
        ).returning(DomainBacklink)
        result = await self._session.execute(statement)
        await self._session.flush()
        return result.scalar_one()

    async def delete_stale(self, before: datetime) -> int:
        result = await self._session.execute(delete(DomainBacklink).where(DomainBacklink.fetched_at < before))
        return int(cast(CursorResult[Any], result).rowcount or 0)


class SemrushInsightRepository(BaseRepository):
    async def get(self, project_id: int, kind: str, subject: str) -> SemrushInsight | None:
        result = await self._session.execute(
            select(SemrushInsight).where(
                SemrushInsight.project_id == project_id,
                SemrushInsight.kind == kind,
                SemrushInsight.subject == subject,
            )
        )
        return result.scalar_one_or_none()

    async def upsert(self, row: SemrushInsight) -> SemrushInsight:
        values: dict[str, Any] = {
            "project_id": row.project_id,
            "kind": row.kind,
            "subject": row.subject,
            "payload": row.payload,
            "fetched_at": row.fetched_at or datetime.now(tz=UTC),
        }
        base = insert(SemrushInsight).values(**values)
        update_values = {
            key: getattr(base.excluded, key) for key in values if key not in {"project_id", "kind", "subject"}
        }
        statement = base.on_conflict_do_update(
            index_elements=["project_id", "kind", "subject"],
            set_=update_values,
        ).returning(SemrushInsight)
        result = await self._session.execute(statement)
        await self._session.flush()
        saved = result.scalar_one()
        await self._session.refresh(saved)
        return saved

    async def list_by_kind(
        self,
        project_id: int,
        kind: str,
        *,
        subject: str | None = None,
    ) -> Sequence[SemrushInsight]:
        query = select(SemrushInsight).where(
            SemrushInsight.project_id == project_id,
            SemrushInsight.kind == kind,
        )
        if subject is not None:
            query = query.where(SemrushInsight.subject == subject)
        result = await self._session.execute(
            query.order_by(SemrushInsight.fetched_at.desc(), SemrushInsight.id)
        )
        return result.scalars().all()

    async def delete_stale(self, before: datetime) -> int:
        result = await self._session.execute(delete(SemrushInsight).where(SemrushInsight.fetched_at < before))
        return int(cast(CursorResult[Any], result).rowcount or 0)
