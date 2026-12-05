"""Global application settings stored in the database."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from research_panel.models.base import Base, IntIdMixin

DEFAULT_RETENTION_DAYS = 365


class AppSettings(Base, IntIdMixin):
    """Single-row table with global policies such as data retention."""

    __tablename__ = "app_settings"
    __table_args__ = (CheckConstraint("retention_days > 0", name="retention_days_positive"),)

    retention_days: Mapped[int] = mapped_column(
        nullable=False,
        default=DEFAULT_RETENTION_DAYS,
        server_default=str(DEFAULT_RETENTION_DAYS),
    )
    pages_proxy_url_encrypted: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
