"""Competitor registry of a project."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from research_panel.models.base import Base, IntIdMixin
from research_panel.models.enums import CompetitorSource, enum_column

if TYPE_CHECKING:
    from research_panel.models.project import Project


class Competitor(Base, IntIdMixin):
    """A competitor site tracked inside a project."""

    __tablename__ = "competitors"
    __table_args__ = (UniqueConstraint("project_id", "url", name="uq_competitors_project_id_url"),)

    project_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    domain: Mapped[str] = mapped_column(String(255), nullable=False, default="", server_default="")
    is_valid: Mapped[bool] = mapped_column(nullable=False, default=True, server_default="true")
    error: Mapped[str | None] = mapped_column(Text)
    source: Mapped[CompetitorSource] = mapped_column(
        enum_column(CompetitorSource, "competitor_source"),
        nullable=False,
        default=CompetitorSource.MANUAL,
        server_default=CompetitorSource.MANUAL.value,
    )
    score: Mapped[float | None] = mapped_column(Float)
    discovered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    best_url: Mapped[str | None] = mapped_column(String(2048))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    project: Mapped[Project] = relationship(back_populates="competitors", lazy="raise")
