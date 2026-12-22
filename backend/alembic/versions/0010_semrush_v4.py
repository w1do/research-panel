"""semrush v4 insights storage

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-22 09:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "keyword_metrics",
        sa.Column("project_id", sa.BigInteger(), nullable=False),
        sa.Column("keyword", sa.Text(), nullable=False),
        sa.Column("keyword_norm", sa.Text(), nullable=False),
        sa.Column("month", sa.String(length=7), nullable=False),
        sa.Column("search_volume", sa.Integer(), nullable=True),
        sa.Column("cpc", sa.Float(), nullable=True),
        sa.Column("keyword_difficulty", sa.Integer(), nullable=True),
        sa.Column("competitive_density", sa.Float(), nullable=True),
        sa.Column(
            "intents",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column(
            "trends",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column(
            "serp_features",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column("source", sa.String(length=32), server_default="semrush", nullable=False),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_keyword_metrics_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_keyword_metrics")),
        sa.UniqueConstraint(
            "project_id",
            "keyword_norm",
            "month",
            name="uq_keyword_metrics_project_id_keyword_norm_month",
        ),
    )
    op.create_index(op.f("ix_keyword_metrics_project_id"), "keyword_metrics", ["project_id"], unique=False)

    op.create_table(
        "domain_metrics_monthly",
        sa.Column("project_id", sa.BigInteger(), nullable=False),
        sa.Column("domain", sa.String(length=255), nullable=False),
        sa.Column("month", sa.String(length=7), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=True),
        sa.Column("organic_positions", sa.Integer(), nullable=True),
        sa.Column("organic_traffic", sa.Integer(), nullable=True),
        sa.Column("positions_top3", sa.Integer(), nullable=True),
        sa.Column("positions_top4_10", sa.Integer(), nullable=True),
        sa.Column("positions_top11_20", sa.Integer(), nullable=True),
        sa.Column("new_keywords", sa.Integer(), nullable=True),
        sa.Column("lost_keywords", sa.Integer(), nullable=True),
        sa.Column("branded_traffic", sa.Integer(), nullable=True),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_domain_metrics_monthly_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_domain_metrics_monthly")),
        sa.UniqueConstraint(
            "project_id",
            "domain",
            "month",
            name="uq_domain_metrics_monthly_project_id_domain_month",
        ),
    )
    op.create_index(
        op.f("ix_domain_metrics_monthly_project_id"),
        "domain_metrics_monthly",
        ["project_id"],
        unique=False,
    )

    op.create_table(
        "domain_backlinks",
        sa.Column("project_id", sa.BigInteger(), nullable=False),
        sa.Column("domain", sa.String(length=255), nullable=False),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("backlinks_count", sa.Integer(), nullable=True),
        sa.Column("domains_count", sa.Integer(), nullable=True),
        sa.Column("follows", sa.Integer(), nullable=True),
        sa.Column("nofollows", sa.Integer(), nullable=True),
        sa.Column("new_backlinks", sa.Integer(), nullable=True),
        sa.Column("lost_backlinks", sa.Integer(), nullable=True),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_domain_backlinks_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_domain_backlinks")),
        sa.UniqueConstraint("project_id", "domain", name="uq_domain_backlinks_project_id_domain"),
    )
    op.create_index(op.f("ix_domain_backlinks_project_id"), "domain_backlinks", ["project_id"], unique=False)

    op.create_table(
        "semrush_insights",
        sa.Column("project_id", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("subject", sa.String(length=512), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_semrush_insights_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_semrush_insights")),
        sa.UniqueConstraint(
            "project_id",
            "kind",
            "subject",
            name="uq_semrush_insights_project_id_kind_subject",
        ),
    )
    op.create_index(op.f("ix_semrush_insights_project_id"), "semrush_insights", ["project_id"], unique=False)
    op.create_index(
        "ix_semrush_insights_project_id_kind",
        "semrush_insights",
        ["project_id", "kind"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_semrush_insights_project_id_kind", table_name="semrush_insights")
    op.drop_index(op.f("ix_semrush_insights_project_id"), table_name="semrush_insights")
    op.drop_table("semrush_insights")
    op.drop_index(op.f("ix_domain_backlinks_project_id"), table_name="domain_backlinks")
    op.drop_table("domain_backlinks")
    op.drop_index(op.f("ix_domain_metrics_monthly_project_id"), table_name="domain_metrics_monthly")
    op.drop_table("domain_metrics_monthly")
    op.drop_index(op.f("ix_keyword_metrics_project_id"), table_name="keyword_metrics")
    op.drop_table("keyword_metrics")
