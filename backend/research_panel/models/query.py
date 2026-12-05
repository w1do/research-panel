"""Key queries of a project."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, String, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from research_panel.models.base import Base, IntIdMixin

if TYPE_CHECKING:
    from research_panel.models.project import Project


class KeyQuery(Base, IntIdMixin):
    """A search query tracked inside a project."""

    __tablename__ = "key_queries"
    __table_args__ = (
        Index("uq_key_queries_project_id_text_lower", "project_id", func.lower(text("text")), unique=True),
    )

    project_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    text: Mapped[str] = mapped_column(String(300), nullable=False)
    position: Mapped[int] = mapped_column(nullable=False, default=0, server_default="0")
    is_main: Mapped[bool] = mapped_column(nullable=False, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    project: Mapped[Project] = relationship(
        back_populates="queries",
        foreign_keys="KeyQuery.project_id",
        lazy="raise",
    )
