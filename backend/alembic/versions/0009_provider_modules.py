"""provider modules discovery mode

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-21 12:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "competitor_discoveries",
        sa.Column("mode", sa.String(length=32), server_default="combined", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("competitor_discoveries", "mode")
