from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from research_panel.models.base import Base, IntIdMixin


class KeywordMetric(Base, IntIdMixin):
    __tablename__ = "keyword_metrics"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "keyword_norm",
            "month",
            name="uq_keyword_metrics_project_id_keyword_norm_month",
        ),
    )

    project_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    keyword: Mapped[str] = mapped_column(Text, nullable=False)
    keyword_norm: Mapped[str] = mapped_column(Text, nullable=False)
    month: Mapped[str] = mapped_column(String(7), nullable=False)
    search_volume: Mapped[int | None] = mapped_column(Integer)
    cpc: Mapped[float | None] = mapped_column(Float)
    keyword_difficulty: Mapped[int | None] = mapped_column(Integer)
    competitive_density: Mapped[float | None] = mapped_column(Float)
    intents: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    trends: Mapped[list[int]] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    serp_features: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default="[]",
    )
    source: Mapped[str] = mapped_column(
        String(32), nullable=False, default="semrush", server_default="semrush"
    )
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class DomainMetricMonthly(Base, IntIdMixin):
    __tablename__ = "domain_metrics_monthly"
    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "domain",
            "month",
            name="uq_domain_metrics_monthly_project_id_domain_month",
        ),
    )

    project_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    domain: Mapped[str] = mapped_column(String(255), nullable=False)
    month: Mapped[str] = mapped_column(String(7), nullable=False)
    rank: Mapped[int | None] = mapped_column(Integer)
    organic_positions: Mapped[int | None] = mapped_column(Integer)
    organic_traffic: Mapped[int | None] = mapped_column(Integer)
    positions_top3: Mapped[int | None] = mapped_column(Integer)
    positions_top4_10: Mapped[int | None] = mapped_column(Integer)
    positions_top11_20: Mapped[int | None] = mapped_column(Integer)
    new_keywords: Mapped[int | None] = mapped_column(Integer)
    lost_keywords: Mapped[int | None] = mapped_column(Integer)
    branded_traffic: Mapped[int | None] = mapped_column(Integer)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class DomainBacklink(Base, IntIdMixin):
    __tablename__ = "domain_backlinks"
    __table_args__ = (UniqueConstraint("project_id", "domain", name="uq_domain_backlinks_project_id_domain"),)

    project_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    domain: Mapped[str] = mapped_column(String(255), nullable=False)
    score: Mapped[float | None] = mapped_column(Float)
    backlinks_count: Mapped[int | None] = mapped_column(Integer)
    domains_count: Mapped[int | None] = mapped_column(Integer)
    follows: Mapped[int | None] = mapped_column(Integer)
    nofollows: Mapped[int | None] = mapped_column(Integer)
    new_backlinks: Mapped[int | None] = mapped_column(Integer)
    lost_backlinks: Mapped[int | None] = mapped_column(Integer)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class SemrushInsight(Base, IntIdMixin):
    __tablename__ = "semrush_insights"
    __table_args__ = (
        UniqueConstraint("project_id", "kind", "subject", name="uq_semrush_insights_project_id_kind_subject"),
        Index("ix_semrush_insights_project_id_kind", "project_id", "kind"),
    )

    project_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    subject: Mapped[str] = mapped_column(String(512), nullable=False)
    payload: Mapped[Any] = mapped_column(JSONB, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
