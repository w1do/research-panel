"""snapshot diff, system actor and monitoring indexes

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-03 01:00:00.000000

Snapshots stay a regular table: the retention policy plus the
(project_id, created_at) index covers monitoring history without the
composite primary key that declarative partitioning would force.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "snapshots",
        sa.Column("diff", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.drop_constraint(op.f("ck_audit_log_audit_actor"), "audit_log", type_="check")
    op.create_check_constraint(
        op.f("ck_audit_log_audit_actor"),
        "audit_log",
        "actor IN ('ui', 'mcp', 'system')",
    )
    op.create_index("ix_runs_project_id_kind", "runs", ["project_id", "kind"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_runs_project_id_kind", table_name="runs")
    op.execute("UPDATE audit_log SET actor = 'ui' WHERE actor = 'system'")
    op.drop_constraint(op.f("ck_audit_log_audit_actor"), "audit_log", type_="check")
    op.create_check_constraint(
        op.f("ck_audit_log_audit_actor"),
        "audit_log",
        "actor IN ('ui', 'mcp')",
    )
    op.drop_column("snapshots", "diff")
