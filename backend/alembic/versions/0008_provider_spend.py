"""provider spend accounting

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-05 06:10:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "app_settings",
        sa.Column("provider_spend_limits", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "app_settings",
        sa.Column("provider_spend_rates", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "app_settings",
        sa.Column(
            "provider_spend_warn_percent",
            sa.Integer(),
            server_default="80",
            nullable=False,
        ),
    )
    op.create_table(
        "provider_spend",
        sa.Column(
            "provider",
            sa.Enum(
                "serpapi",
                "keysso",
                "semrush",
                "llm",
                name="provider_spend_provider",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("requests", sa.Integer(), server_default="0", nullable=False),
        sa.Column("credits", sa.Float(), server_default="0", nullable=False),
        sa.Column("projects", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False),
        sa.Column("operations", postgresql.JSONB(astext_type=sa.Text()), server_default="{}", nullable=False),
        sa.Column("warning_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("blocked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_provider_spend")),
        sa.UniqueConstraint(
            "provider",
            "period_start",
            name="uq_provider_spend_provider_period_start",
        ),
    )
    op.create_index(op.f("ix_provider_spend_provider"), "provider_spend", ["provider"], unique=False)
    op.create_index(
        op.f("ix_provider_spend_period_start"),
        "provider_spend",
        ["period_start"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_provider_spend_period_start"), table_name="provider_spend")
    op.drop_index(op.f("ix_provider_spend_provider"), table_name="provider_spend")
    op.drop_table("provider_spend")
    op.drop_column("app_settings", "provider_spend_warn_percent")
    op.drop_column("app_settings", "provider_spend_rates")
    op.drop_column("app_settings", "provider_spend_limits")
