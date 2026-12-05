"""Celery application configuration."""

from __future__ import annotations

import logging
import os

from celery import Celery  # type: ignore[import-untyped]
from celery.schedules import crontab  # type: ignore[import-untyped]
from celery.signals import (  # type: ignore[import-untyped]
    after_setup_logger,
    after_setup_task_logger,
    beat_init,
    celeryd_init,
    worker_process_init,
)

from research_panel.core.logging import attach_redaction, configure_logging

celery_app = Celery(
    "research_panel",
    broker=os.environ.get("REDIS_URL", "redis://redis:6379/0"),
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_time_limit=900,
    task_soft_time_limit=840,
    timezone=os.environ.get("TZ", "Europe/Moscow"),
    enable_utc=True,
    broker_connection_retry_on_startup=True,
    worker_hijack_root_logger=False,
    worker_redirect_stdouts=False,
    include=[
        "research_panel.tasks.research",
        "research_panel.tasks.maintenance",
    ],
    beat_schedule={
        "schedule-monitoring": {
            "task": "research_panel.schedule_monitoring",
            "schedule": crontab(hour=0, minute=0),
        },
        "cleanup-stale-runs": {
            "task": "research_panel.cleanup_stale_runs",
            "schedule": crontab(minute="*/15"),
        },
        "purge-expired": {
            "task": "research_panel.purge_expired",
            "schedule": crontab(hour=3, minute=30),
        },
    },
)


def setup_celery_logging(level: str | None = None) -> None:
    """Configure logging in worker and beat processes."""
    configure_logging(level or os.environ.get("LOG_LEVEL", "INFO"))


@celeryd_init.connect  # type: ignore[untyped-decorator]
def _init_celeryd_logging(**_: object) -> None:
    setup_celery_logging()


@worker_process_init.connect  # type: ignore[untyped-decorator]
def _init_worker_process_logging(**_: object) -> None:
    setup_celery_logging()


@beat_init.connect  # type: ignore[untyped-decorator]
def _init_beat_logging(**_: object) -> None:
    setup_celery_logging()


@after_setup_logger.connect  # type: ignore[untyped-decorator]
def _attach_celery_redaction(logger: object = None, **_: object) -> None:
    setup_celery_logging()
    attach_redaction(logger if isinstance(logger, logging.Logger) else None)


@after_setup_task_logger.connect  # type: ignore[untyped-decorator]
def _attach_task_redaction(logger: object = None, **_: object) -> None:
    attach_redaction(logger if isinstance(logger, logging.Logger) else None)
