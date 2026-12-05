"""Application settings loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import EmailStr, Field, SecretStr, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

DEFAULT_SECRET_KEY = "dev-only-secret-key-change-me-in-env-32"


class Settings(BaseSettings):
    """Runtime configuration.

    Only the administrator credentials, the MCP token and infrastructure
    connection strings live in the environment. API keys of external services
    are stored encrypted in the database instead.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        hide_input_in_errors=True,
    )

    admin_email: EmailStr
    admin_password: SecretStr = Field(min_length=8)
    mcp_token: SecretStr = Field(min_length=16)

    database_url: str = "postgresql+asyncpg://postgres:postgres@postgres:5432/research_panel"
    redis_url: str = "redis://redis:6379/0"
    secret_key: SecretStr = Field(min_length=32)
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://localhost:3000"]
    )
    tz: str = "Europe/Moscow"
    log_level: str = "INFO"
    research_max_domains: int = Field(default=30, ge=1)
    keywords_per_domain: int = Field(default=100, ge=1, le=1000)
    research_demand_fullsearch_limit: int = Field(default=300, ge=1, le=500)
    research_demand_related_limit: int = Field(default=150, ge=1, le=500)
    research_demand_questions_limit: int = Field(default=50, ge=1, le=500)
    research_demand_head_count: int = Field(default=2, ge=0, le=5)
    research_demand_synonym_seed_count: int = Field(default=2, ge=0, le=3)
    research_demand_expansion_fullsearch_limit: int = Field(default=100, ge=1, le=500)
    research_topic_synonyms_extra: dict[str, list[str]] = Field(default_factory=dict)
    research_serp_extra_queries: int = Field(default=3, ge=0, le=10)
    provider_cache_ttl_seconds: int = Field(default=21600, ge=0)
    task_mode: Literal["celery", "inline"] = "celery"
    stale_running_minutes: int = Field(default=30, ge=1)
    stale_pending_minutes: int = Field(default=60, ge=1)

    @field_validator("admin_password", "mcp_token", "secret_key")
    @classmethod
    def _reject_stub_secrets(cls, value: SecretStr, info: ValidationInfo) -> SecretStr:
        raw = value.get_secret_value()
        if raw == DEFAULT_SECRET_KEY or "change-me" in raw.casefold():
            field_name = info.field_name or "secret"
            env_name = {
                "admin_password": "ADMIN_PASSWORD",
                "mcp_token": "MCP_TOKEN",
                "secret_key": "SECRET_KEY",
            }.get(field_name, field_name.upper())
            message = f"Переменная {env_name} содержит заглушку — задайте настоящее значение"
            raise ValueError(message)
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("tz")
    @classmethod
    def _validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as error:
            message = f"Неизвестная таймзона: {value}"
            raise ValueError(message) from error
        return value


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings singleton."""
    return Settings()  # type: ignore[call-arg]
