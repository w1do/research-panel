"""project site url, run created_at and force_refresh

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-02 23:20:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("projects", sa.Column("site_url", sa.String(length=2048), nullable=True))
    op.add_column("projects", sa.Column("site_domain", sa.String(length=255), nullable=True))
    op.add_column(
        "runs",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column(
        "runs",
        sa.Column("force_refresh", sa.Boolean(), server_default="false", nullable=False),
    )
    op.create_index("ix_runs_project_id_created_at", "runs", ["project_id", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_runs_project_id_created_at", table_name="runs")
    op.drop_column("runs", "force_refresh")
    op.drop_column("runs", "created_at")
    op.drop_column("projects", "site_domain")
    op.drop_column("projects", "site_url")
