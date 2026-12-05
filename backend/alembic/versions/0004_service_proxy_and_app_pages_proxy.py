"""service settings region removal and application pages proxy

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-03 04:30:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("service_settings", "region")
    op.add_column("app_settings", sa.Column("pages_proxy_url_encrypted", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("app_settings", "pages_proxy_url_encrypted")
    op.add_column("service_settings", sa.Column("region", sa.String(length=120), nullable=True))
