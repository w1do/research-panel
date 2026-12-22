"""Enumerations persisted as VARCHAR with value checks."""

from __future__ import annotations

from enum import StrEnum

from sqlalchemy import Enum


def enum_column(enum_cls: type[StrEnum], name: str) -> Enum:
    """Build a non-native enum column type storing member values."""
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        length=32,
        validate_strings=True,
        create_constraint=True,
        values_callable=lambda members: [str(member.value) for member in members],
    )


class SerpType(StrEnum):
    """Тип страницы результатов поиска.

    `organic` — только органическая выдача, без рекламных блоков.
    """

    ORGANIC = "organic"


class SearchEngine(StrEnum):
    """Поисковая система, по которой снимается выдача.

    `google` — Google, `yandex` — Яндекс.
    """

    GOOGLE = "google"
    YANDEX = "yandex"


class Device(StrEnum):
    """Профиль устройства, под который снимается выдача.

    `desktop` — десктопная выдача, `mobile` — мобильная.
    """

    DESKTOP = "desktop"
    MOBILE = "mobile"


class CompetitorSource(StrEnum):
    """Источник появления конкурента в проекте.

    `manual` — добавлен вручную; `serp` — кандидат автоподбора, которого принял пользователь
    (исходный источник мог быть SERP, Keys.so или SemRush); `auto` — кандидат, добавленный
    автоматически по порогу.
    """

    MANUAL = "manual"
    SERP = "serp"
    AUTO = "auto"


class DiscoveryStatus(StrEnum):
    """Состояние автоматического поиска конкурентов."""

    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    PARTIAL = "partial"
    ERROR = "error"


class DiscoveryMode(StrEnum):
    """Режим автоматического поиска конкурентов.

    `combined` — все включённые источники и сигнал SemRush по запросу;
    `semrush` — только SemRush: выдача по запросу и пересечение конкурентов.
    """

    COMBINED = "combined"
    SEMRUSH = "semrush"


class CandidateStatus(StrEnum):
    """Состояние кандидата в конкуренты."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    AUTO_ADDED = "auto_added"


class RunKind(StrEnum):
    """Вид запуска.

    `research` — разовый анализ по запросу, `monitoring` — плановый или ручной съём позиций.
    """

    RESEARCH = "research"
    MONITORING = "monitoring"


class RunStatus(StrEnum):
    """Состояние запуска.

    `pending` — в очереди, `running` — выполняется, `success` — все источники ответили,
    `partial` — часть источников не ответила, `error` — запуск завершился ошибкой.
    """

    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    PARTIAL = "partial"
    ERROR = "error"


class TriggeredBy(StrEnum):
    """Кто инициировал запуск.

    `ui` — веб-интерфейс, `mcp` — MCP-сервер, `schedule` — планировщик.
    """

    UI = "ui"
    MCP = "mcp"
    SCHEDULE = "schedule"


class RecommendationStatus(StrEnum):
    """Итог запроса рекомендации к LLM.

    `success` — рекомендация получена, `error` — модель не ответила или ответ не разобран.
    """

    SUCCESS = "success"
    ERROR = "error"


class ContentBriefStatus(StrEnum):
    """Состояние контент-брифа.

    `pending` — в очереди, `success` — бриф получен, `error` — модель не ответила или ответ не разобран.
    """

    PENDING = "pending"
    SUCCESS = "success"
    ERROR = "error"


class ServiceName(StrEnum):
    """Внешний сервис, настройки которого редактируются из интерфейса.

    `serpapi` — SerpAPI, `keysso` — Keys.so, `semrush` — Semrush, `llm` — LLM-шлюз OpenCode Go.
    """

    SERPAPI = "serpapi"
    KEYSSO = "keysso"
    SEMRUSH = "semrush"
    LLM = "llm"


class Actor(StrEnum):
    """Кто выполнил изменяющую операцию; попадает в журнал аудита.

    `ui` — пользователь интерфейса, `mcp` — MCP-сервер, `system` — фоновые задачи.
    """

    UI = "ui"
    MCP = "mcp"
    SYSTEM = "system"
