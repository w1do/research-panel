"""Persistence of competitor discovery runs and candidates."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select

from research_panel.models.competitor_discovery import CompetitorCandidate, CompetitorDiscovery
from research_panel.models.enums import CandidateStatus, DiscoveryStatus
from research_panel.repositories.base import BaseRepository


class CompetitorDiscoveryRepository(BaseRepository):
    """Queries for discovery runs."""

    async def create(self, discovery: CompetitorDiscovery) -> CompetitorDiscovery:
        self._session.add(discovery)
        await self.flush()
        return discovery

    async def get(self, project_id: int, discovery_id: int) -> CompetitorDiscovery | None:
        result = await self._session.execute(
            select(CompetitorDiscovery).where(
                CompetitorDiscovery.project_id == project_id,
                CompetitorDiscovery.id == discovery_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_by_id(self, discovery_id: int) -> CompetitorDiscovery | None:
        result = await self._session.execute(
            select(CompetitorDiscovery).where(CompetitorDiscovery.id == discovery_id)
        )
        return result.scalar_one_or_none()

    async def latest(self, project_id: int) -> CompetitorDiscovery | None:
        result = await self._session.execute(
            select(CompetitorDiscovery)
            .where(CompetitorDiscovery.project_id == project_id)
            .order_by(CompetitorDiscovery.created_at.desc(), CompetitorDiscovery.id.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def active(self, project_id: int) -> CompetitorDiscovery | None:
        result = await self._session.execute(
            select(CompetitorDiscovery)
            .where(
                CompetitorDiscovery.project_id == project_id,
                CompetitorDiscovery.status.in_((DiscoveryStatus.PENDING, DiscoveryStatus.RUNNING)),
            )
            .order_by(CompetitorDiscovery.created_at.desc(), CompetitorDiscovery.id.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()


class CompetitorCandidateRepository(BaseRepository):
    """Queries for discovery candidates."""

    async def list_by_discovery(self, discovery_id: int) -> Sequence[CompetitorCandidate]:
        result = await self._session.execute(
            select(CompetitorCandidate)
            .where(CompetitorCandidate.discovery_id == discovery_id)
            .order_by(CompetitorCandidate.score.desc().nullslast(), CompetitorCandidate.id)
        )
        return result.scalars().all()

    async def list_by_project(self, project_id: int) -> Sequence[CompetitorCandidate]:
        result = await self._session.execute(
            select(CompetitorCandidate)
            .where(CompetitorCandidate.project_id == project_id)
            .order_by(CompetitorCandidate.id)
        )
        return result.scalars().all()

    async def get(self, project_id: int, candidate_id: int) -> CompetitorCandidate | None:
        result = await self._session.execute(
            select(CompetitorCandidate).where(
                CompetitorCandidate.project_id == project_id,
                CompetitorCandidate.id == candidate_id,
            )
        )
        return result.scalar_one_or_none()

    async def list_pending_by_ids(
        self,
        project_id: int,
        candidate_ids: Sequence[int],
    ) -> Sequence[CompetitorCandidate]:
        result = await self._session.execute(
            select(CompetitorCandidate).where(
                CompetitorCandidate.project_id == project_id,
                CompetitorCandidate.id.in_(candidate_ids),
                CompetitorCandidate.status == CandidateStatus.PENDING,
            )
        )
        return result.scalars().all()
