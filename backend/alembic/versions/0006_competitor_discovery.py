"""automatic competitor discovery

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-05 03:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("competitors", sa.Column("score", sa.Float(), nullable=True))
    op.add_column("competitors", sa.Column("discovered_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("competitors", sa.Column("best_url", sa.String(length=2048), nullable=True))
    op.drop_constraint("competitor_source", "competitors", type_="check")
    op.create_check_constraint(
        "competitor_source",
        "competitors",
        "source IN ('manual', 'serp', 'auto')",
    )
    op.add_column(
        "app_settings",
        sa.Column("competitor_exclude_domains", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "app_settings",
        sa.Column(
            "competitor_autoadd_threshold",
            sa.Float(),
            server_default="0.5",
            nullable=False,
        ),
    )
    op.add_column(
        "app_settings",
        sa.Column("competitor_serp_keywords", sa.Integer(), server_default="20", nullable=False),
    )
    op.add_column(
        "app_settings",
        sa.Column("competitor_min_sources", sa.Integer(), server_default="2", nullable=False),
    )
    op.add_column(
        "app_settings",
        sa.Column(
            "competitor_portal_pagesinindex",
            sa.Integer(),
            server_default="100000",
            nullable=False,
        ),
    )
    op.add_column(
        "app_settings",
        sa.Column("competitor_portal_vis", sa.Integer(), server_default="50000", nullable=False),
    )

    op.create_table(
        "competitor_discoveries",
        sa.Column("project_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "running",
                "success",
                "partial",
                "error",
                name="competitor_discovery_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "source_statuses", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False
        ),
        sa.Column("stats", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_competitor_discoveries_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_competitor_discoveries")),
    )
    op.create_index(
        op.f("ix_competitor_discoveries_project_id"),
        "competitor_discoveries",
        ["project_id"],
        unique=False,
    )
    op.create_table(
        "competitor_candidates",
        sa.Column("project_id", sa.BigInteger(), nullable=False),
        sa.Column("discovery_id", sa.BigInteger(), nullable=False),
        sa.Column("domain", sa.String(length=255), nullable=False),
        sa.Column("url", sa.String(length=2048), nullable=False),
        sa.Column("best_url", sa.String(length=2048), nullable=True),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("sources", postgresql.JSONB(astext_type=sa.Text()), server_default="[]", nullable=False),
        sa.Column("signals", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False),
        sa.Column("reason", sa.Text(), server_default="", nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "accepted",
                "rejected",
                "auto_added",
                name="competitor_candidate_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.ForeignKeyConstraint(
            ["discovery_id"],
            ["competitor_discoveries.id"],
            name=op.f("fk_competitor_candidates_discovery_id_competitor_discoveries"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_competitor_candidates_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_competitor_candidates")),
        sa.UniqueConstraint(
            "project_id",
            "domain",
            name="uq_competitor_candidates_project_id_domain",
        ),
    )
    op.create_index(
        op.f("ix_competitor_candidates_project_id"),
        "competitor_candidates",
        ["project_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_competitor_candidates_discovery_id"),
        "competitor_candidates",
        ["discovery_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_competitor_candidates_discovery_id"), table_name="competitor_candidates")
    op.drop_index(op.f("ix_competitor_candidates_project_id"), table_name="competitor_candidates")
    op.drop_table("competitor_candidates")
    op.drop_index(op.f("ix_competitor_discoveries_project_id"), table_name="competitor_discoveries")
    op.drop_table("competitor_discoveries")
    for column in (
        "competitor_portal_vis",
        "competitor_portal_pagesinindex",
        "competitor_min_sources",
        "competitor_serp_keywords",
        "competitor_autoadd_threshold",
        "competitor_exclude_domains",
    ):
        op.drop_column("app_settings", column)
    op.drop_constraint("competitor_source", "competitors", type_="check")
    op.create_check_constraint(
        "competitor_source",
        "competitors",
        "source IN ('manual', 'serp')",
    )
    op.drop_column("competitors", "best_url")
    op.drop_column("competitors", "discovered_at")
    op.drop_column("competitors", "score")
