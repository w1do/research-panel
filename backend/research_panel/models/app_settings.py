"""Global application settings stored in the database."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Float, Integer, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from research_panel.models.base import Base, IntIdMixin

DEFAULT_RETENTION_DAYS = 365
DEFAULT_COMPETITOR_AUTOADD_THRESHOLD = 0.5
DEFAULT_COMPETITOR_SERP_KEYWORDS = 20
DEFAULT_COMPETITOR_MIN_SOURCES = 2
DEFAULT_COMPETITOR_PORTAL_PAGESININDEX = 100000
DEFAULT_COMPETITOR_PORTAL_VIS = 50000
DEFAULT_COMPETITOR_EXCLUDE_DOMAINS: tuple[str, ...] = (
    "vk.com",
    "ok.ru",
    "youtube.com",
    "rutube.ru",
    "dzen.ru",
    "zen.yandex.ru",
    "mail.ru",
    "yandex.ru",
    "google.com",
    "t.me",
    "telegram.me",
    "wikipedia.org",
    "wildberries.ru",
    "ozon.ru",
    "avito.ru",
    "market.yandex.ru",
    "aliexpress.ru",
    "amazon.com",
    "ebay.com",
    "2gis.ru",
    "yell.ru",
    "zoon.ru",
    "flamp.ru",
    "otzovik.com",
    "irecommend.ru",
    "tripadvisor.ru",
    "yelp.com",
    "habr.com",
    "vc.ru",
    "rbc.ru",
    "ria.ru",
    "lenta.ru",
    "forbes.ru",
    "kommersant.ru",
    "vedomosti.ru",
    "gazeta.ru",
    "kp.ru",
    "iz.ru",
    "tass.ru",
    "interfax.ru",
    "pikabu.ru",
    "reddit.com",
    "pinterest.com",
    "instagram.com",
    "facebook.com",
    "twitter.com",
    "x.com",
    "linkedin.com",
    "tiktok.com",
)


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
    competitor_exclude_domains: Mapped[list[str] | None] = mapped_column(JSONB)
    competitor_autoadd_threshold: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=DEFAULT_COMPETITOR_AUTOADD_THRESHOLD,
        server_default=str(DEFAULT_COMPETITOR_AUTOADD_THRESHOLD),
    )
    competitor_serp_keywords: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=DEFAULT_COMPETITOR_SERP_KEYWORDS,
        server_default=str(DEFAULT_COMPETITOR_SERP_KEYWORDS),
    )
    competitor_min_sources: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=DEFAULT_COMPETITOR_MIN_SOURCES,
        server_default=str(DEFAULT_COMPETITOR_MIN_SOURCES),
    )
    competitor_portal_pagesinindex: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=DEFAULT_COMPETITOR_PORTAL_PAGESININDEX,
        server_default=str(DEFAULT_COMPETITOR_PORTAL_PAGESININDEX),
    )
    competitor_portal_vis: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=DEFAULT_COMPETITOR_PORTAL_VIS,
        server_default=str(DEFAULT_COMPETITOR_PORTAL_VIS),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
