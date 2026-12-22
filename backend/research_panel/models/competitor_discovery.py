"""Automatic competitor discovery runs and candidates."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from research_panel.models.base import Base, IntIdMixin
from research_panel.models.enums import CandidateStatus, DiscoveryStatus, enum_column

if TYPE_CHECKING:
    from research_panel.models.project import Project


class CompetitorDiscovery(Base, IntIdMixin):
    """One run of automatic competitor discovery."""

    __tablename__ = "competitor_discoveries"

    project_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[DiscoveryStatus] = mapped_column(
        enum_column(DiscoveryStatus, "competitor_discovery_status"),
        nullable=False,
        default=DiscoveryStatus.PENDING,
        server_default=DiscoveryStatus.PENDING.value,
    )
    mode: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="combined",
        server_default="combined",
    )
    error: Mapped[str | None] = mapped_column(Text)
    source_statuses: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    stats: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    calibration: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    project: Mapped[Project] = relationship(lazy="raise")
    candidates: Mapped[list[CompetitorCandidate]] = relationship(
        back_populates="discovery",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
        order_by="CompetitorCandidate.score.desc()",
    )


class CompetitorCandidate(Base, IntIdMixin):
    """A domain suggested by automatic discovery."""

    __tablename__ = "competitor_candidates"
    __table_args__ = (
        UniqueConstraint("project_id", "domain", name="uq_competitor_candidates_project_id_domain"),
    )

    project_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    discovery_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("competitor_discoveries.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    domain: Mapped[str] = mapped_column(String(255), nullable=False)
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    best_url: Mapped[str | None] = mapped_column(String(2048))
    score: Mapped[float | None] = mapped_column(Float)
    sources: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    signals: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict, server_default="{}")
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    status: Mapped[CandidateStatus] = mapped_column(
        enum_column(CandidateStatus, "competitor_candidate_status"),
        nullable=False,
        default=CandidateStatus.PENDING,
        server_default=CandidateStatus.PENDING.value,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    discovery: Mapped[CompetitorDiscovery] = relationship(back_populates="candidates", lazy="raise")
