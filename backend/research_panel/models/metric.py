"""Time series metrics extracted from snapshots."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from research_panel.models.base import Base, IntIdMixin


class Metric(Base, IntIdMixin):
    """One numeric metric point for charts."""

    __tablename__ = "metrics"
    __table_args__ = (Index("ix_metrics_project_id_domain_created_at", "project_id", "domain", "created_at"),)

    snapshot_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("snapshots.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    project_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    query_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("key_queries.id", ondelete="SET NULL"),
    )
    domain: Mapped[str] = mapped_column(String(255), nullable=False)
    url: Mapped[str | None] = mapped_column(String(2048))
    metric: Mapped[str] = mapped_column(String(64), nullable=False)
    value: Mapped[float] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
