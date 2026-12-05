"""Per-service settings, including encrypted API keys."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from research_panel.models.base import Base, IntIdMixin
from research_panel.models.enums import ServiceName, enum_column


class ServiceSetting(Base, IntIdMixin):
    """Credentials and options of an external service."""

    __tablename__ = "service_settings"

    service: Mapped[ServiceName] = mapped_column(
        enum_column(ServiceName, "service_name"),
        nullable=False,
        unique=True,
    )
    api_key_encrypted: Mapped[str | None] = mapped_column(Text)
    base_url: Mapped[str | None] = mapped_column(String(500))
    model: Mapped[str | None] = mapped_column(String(120))
    enabled: Mapped[bool] = mapped_column(nullable=False, default=True, server_default="true")
    extra: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
