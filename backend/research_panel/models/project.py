"""SEO project workspace."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import BigInteger, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from research_panel.models.base import Base, IntIdMixin, TimestampMixin
from research_panel.models.enums import Device, SearchEngine, SerpType, enum_column

if TYPE_CHECKING:
    from research_panel.models.competitor import Competitor
    from research_panel.models.query import KeyQuery


class Project(Base, IntIdMixin, TimestampMixin):
    """Workspace project: search parameters plus its queries and competitors."""

    __tablename__ = "projects"

    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    region: Mapped[str | None] = mapped_column(String(120))
    city: Mapped[str | None] = mapped_column(String(120))
    language: Mapped[str] = mapped_column(String(8), nullable=False, default="ru", server_default="ru")
    serp_type: Mapped[SerpType] = mapped_column(
        enum_column(SerpType, "serp_type"),
        nullable=False,
        default=SerpType.ORGANIC,
        server_default=SerpType.ORGANIC.value,
    )
    search_engine: Mapped[SearchEngine] = mapped_column(
        enum_column(SearchEngine, "search_engine"),
        nullable=False,
        default=SearchEngine.GOOGLE,
        server_default=SearchEngine.GOOGLE.value,
    )
    device: Mapped[Device] = mapped_column(
        enum_column(Device, "device"),
        nullable=False,
        default=Device.DESKTOP,
        server_default=Device.DESKTOP.value,
    )
    competitor_criteria: Mapped[str | None] = mapped_column(Text)
    site_url: Mapped[str | None] = mapped_column(String(2048))
    site_domain: Mapped[str | None] = mapped_column(String(255))
    extra_features: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}",
    )
    main_query_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey(
            "key_queries.id",
            ondelete="SET NULL",
            use_alter=True,
            name="fk_projects_main_query_id_key_queries",
        ),
    )
    monitoring_enabled: Mapped[bool] = mapped_column(nullable=False, default=False, server_default="false")

    queries: Mapped[list[KeyQuery]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
        order_by="KeyQuery.position",
        foreign_keys="KeyQuery.project_id",
    )
    competitors: Mapped[list[Competitor]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
        order_by="Competitor.id",
    )
