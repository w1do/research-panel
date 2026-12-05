"""Health check contract."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class HealthRead(BaseModel):
    """Ответ проверки доступности сервиса."""

    status: Literal["ok"] = Field(
        default="ok",
        description="Признак работоспособности процесса; всегда `ok`.",
        examples=["ok"],
    )
    version: str = Field(
        description="Версия развёрнутого бэкенда.",
        examples=["0.1.0"],
    )
