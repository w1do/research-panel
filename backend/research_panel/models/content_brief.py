"""Content briefs generated from a run analysis."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from research_panel.models.base import Base, IntIdMixin
from research_panel.models.enums import ContentBriefStatus, enum_column


class ContentBrief(Base, IntIdMixin):
    """LLM content brief for one cluster or page."""

    __tablename__ = "content_briefs"
    __table_args__ = (
        Index("ix_content_briefs_run_id_created_at", "run_id", "created_at"),
        Index("ix_content_briefs_project_id_created_at", "project_id", "created_at"),
    )

    run_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    project_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    cluster_id: Mapped[str | None] = mapped_column(String(64))
    target_keyword: Mapped[str] = mapped_column(String(300), nullable=False)
    page_type: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[ContentBriefStatus] = mapped_column(
        enum_column(ContentBriefStatus, "content_brief_status"),
        nullable=False,
    )
    error: Mapped[str | None] = mapped_column(Text)
    error_code: Mapped[str | None] = mapped_column(String(64))
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
