"""Research and monitoring runs."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from research_panel.models.base import Base, IntIdMixin
from research_panel.models.enums import RunKind, RunStatus, TriggeredBy, enum_column


class Run(Base, IntIdMixin):
    """A single execution of research or monitoring for a project."""

    __tablename__ = "runs"
    __table_args__ = (
        Index("ix_runs_project_id_created_at", "project_id", "created_at"),
        Index("ix_runs_project_id_kind", "project_id", "kind"),
    )

    project_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    kind: Mapped[RunKind] = mapped_column(enum_column(RunKind, "run_kind"), nullable=False)
    status: Mapped[RunStatus] = mapped_column(
        enum_column(RunStatus, "run_status"),
        nullable=False,
        default=RunStatus.PENDING,
        server_default=RunStatus.PENDING.value,
    )
    query_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("key_queries.id", ondelete="SET NULL"),
        index=True,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)
    parent_run_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("runs.id", ondelete="SET NULL"),
        index=True,
    )
    triggered_by: Mapped[TriggeredBy] = mapped_column(
        enum_column(TriggeredBy, "triggered_by"),
        nullable=False,
        default=TriggeredBy.UI,
        server_default=TriggeredBy.UI.value,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    force_refresh: Mapped[bool] = mapped_column(nullable=False, default=False, server_default="false")
