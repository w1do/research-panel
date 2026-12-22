"""Manifests and capability routing of provider modules."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from research_panel.models.enums import ServiceName

DEFAULT_SERPAPI_BASE_URL = "https://serpapi.com"
DEFAULT_KEYSSO_BASE_URL = "https://api.keys.so"
DEFAULT_SEMRUSH_BASE_URL = "https://api.semrush.com"
DEFAULT_LLM_BASE_URL = "https://opencode.ai/inference/go/openai/v1"
DEFAULT_LLM_MODEL = "deepseek-v4.1-flash"


class Capability(StrEnum):
    """Роль модуля в пайплайне ресерча.

    `serp` — выдача поиска, `demand` — сбор спроса, `keywords` — ключи доменов,
    `competitors` — конкуренты, `related` — похожие запросы, `questions` — вопросы,
    `llm` — генерация текста.
    """

    SERP = "serp"
    DEMAND = "demand"
    KEYWORDS = "keywords"
    COMPETITORS = "competitors"
    RELATED = "related"
    QUESTIONS = "questions"
    LLM = "llm"
    INSIGHTS = "insights"


class SettingType(StrEnum):
    """Тип поля настроек модуля.

    `secret` — write-only секрет, `url` — абсолютный URL, `text` — строка,
    `select` — выбор из options, `number` — число, `boolean` — флаг.
    """

    SECRET = "secret"
    URL = "url"
    TEXT = "text"
    SELECT = "select"
    NUMBER = "number"
    BOOLEAN = "boolean"


@dataclass(frozen=True, slots=True)
class SettingField:
    """Поле настроек модуля в манифесте."""

    key: str
    label: str
    type: SettingType
    default: Any = None
    required: bool = False
    hint: str | None = None
    options: tuple[str, ...] = ()
    write_only: bool = False


@dataclass(frozen=True, slots=True)
class ModuleManifest:
    """Подключаемый модуль провайдера и его контракт настроек."""

    id: ServiceName
    name: str
    description: str
    capabilities: tuple[Capability, ...]
    priority: int
    settings: tuple[SettingField, ...]

    def field(self, key: str) -> SettingField | None:
        return next((item for item in self.settings if item.key == key), None)

    def default(self, key: str) -> Any:
        item = self.field(key)
        return item.default if item is not None else None


SERPAPI_FIELDS = (
    SettingField(
        key="api_key",
        label="API-ключ",
        type=SettingType.SECRET,
        required=True,
        hint="Ключ из личного кабинета SerpAPI",
        write_only=True,
    ),
    SettingField(
        key="base_url",
        label="Базовый URL",
        type=SettingType.URL,
        default=DEFAULT_SERPAPI_BASE_URL,
        hint="Адрес API SerpAPI без завершающего слэша",
    ),
    SettingField(
        key="proxy_url",
        label="Прокси",
        type=SettingType.SECRET,
        hint="Прокси для запросов к SerpAPI",
        write_only=True,
    ),
)

KEYSSO_FIELDS = (
    SettingField(
        key="api_key",
        label="API-ключ",
        type=SettingType.SECRET,
        required=True,
        hint="Ключ из личного кабинета Keys.so",
        write_only=True,
    ),
    SettingField(
        key="base_url",
        label="Базовый URL",
        type=SettingType.URL,
        default=DEFAULT_KEYSSO_BASE_URL,
        hint="Адрес API Keys.so без завершающего слэша",
    ),
    SettingField(
        key="proxy_url",
        label="Прокси",
        type=SettingType.SECRET,
        hint="Прокси для запросов к Keys.so",
        write_only=True,
    ),
)

SEMRUSH_FIELDS = (
    SettingField(
        key="api_key",
        label="API-ключ",
        type=SettingType.SECRET,
        required=False,
        hint="Ключ API v3 (устарел с 16.11.2026, отключается в конце 2027 года)",
        write_only=True,
    ),
    SettingField(
        key="api_key_v4",
        label="API-ключ v4",
        type=SettingType.SECRET,
        required=False,
        hint="Ключ API v4 из раздела API keys личного кабинета SemRush",
        write_only=True,
    ),
    SettingField(
        key="api_version",
        label="Версия API",
        type=SettingType.SELECT,
        default="auto",
        hint="auto — v4 при заданном ключе v4, иначе v3; v4; v3 (устарел)",
        options=("auto", "v4", "v3"),
    ),
    SettingField(
        key="base_url",
        label="Базовый URL",
        type=SettingType.URL,
        default=DEFAULT_SEMRUSH_BASE_URL,
        hint="Адрес API SemRush без завершающего слэша; пути v4 добавляются как /apis/v4/...",
    ),
    SettingField(
        key="proxy_url",
        label="Прокси",
        type=SettingType.SECRET,
        hint="Прокси для обхода географической блокировки SemRush",
        write_only=True,
    ),
)

LLM_FIELDS = (
    SettingField(
        key="api_key",
        label="API-ключ",
        type=SettingType.SECRET,
        required=True,
        hint="Ключ OpenCode Go для доступа к LLM",
        write_only=True,
    ),
    SettingField(
        key="base_url",
        label="Базовый URL",
        type=SettingType.URL,
        default=DEFAULT_LLM_BASE_URL,
        hint="Адрес OpenAI-совместимого API без завершающего слэша",
    ),
    SettingField(
        key="model",
        label="Модель",
        type=SettingType.TEXT,
        default=DEFAULT_LLM_MODEL,
        hint="Идентификатор модели из /api/settings/services/llm/models",
    ),
    SettingField(
        key="proxy_url",
        label="Прокси",
        type=SettingType.SECRET,
        hint="Прокси для запросов к LLM",
        write_only=True,
    ),
)

MANIFESTS: tuple[ModuleManifest, ...] = (
    ModuleManifest(
        id=ServiceName.SERPAPI,
        name="SerpAPI",
        description="Органическая выдача, подсказки поиска, PAA и похожие запросы.",
        capabilities=(
            Capability.SERP,
            Capability.DEMAND,
            Capability.RELATED,
            Capability.QUESTIONS,
        ),
        priority=30,
        settings=SERPAPI_FIELDS,
    ),
    ModuleManifest(
        id=ServiceName.KEYSSO,
        name="Keys.so",
        description="Частотность, похожие ключи, дашборд ключа и ключи конкурентов.",
        capabilities=(
            Capability.DEMAND,
            Capability.KEYWORDS,
            Capability.COMPETITORS,
            Capability.RELATED,
            Capability.QUESTIONS,
        ),
        priority=20,
        settings=KEYSSO_FIELDS,
    ),
    ModuleManifest(
        id=ServiceName.SEMRUSH,
        name="SemRush",
        description="Спрос, похожие и вопросные запросы, ключи и конкуренты.",
        capabilities=(
            Capability.DEMAND,
            Capability.KEYWORDS,
            Capability.COMPETITORS,
            Capability.RELATED,
            Capability.QUESTIONS,
            Capability.INSIGHTS,
        ),
        priority=10,
        settings=SEMRUSH_FIELDS,
    ),
    ModuleManifest(
        id=ServiceName.LLM,
        name="LLM (OpenCode Go)",
        description="Генерация рекомендаций и контент-брифов через OpenAI-совместимый API.",
        capabilities=(Capability.LLM,),
        priority=10,
        settings=LLM_FIELDS,
    ),
)

MANIFEST_BY_ID: dict[ServiceName, ModuleManifest] = {manifest.id: manifest for manifest in MANIFESTS}


def get_manifest(module_id: str | ServiceName) -> ModuleManifest | None:
    """Find a module manifest by its identifier."""
    try:
        service = module_id if isinstance(module_id, ServiceName) else ServiceName(module_id)
    except ValueError:
        return None
    return MANIFEST_BY_ID.get(service)


def manifests_for_capability(capability: Capability) -> tuple[ModuleManifest, ...]:
    """Return enabled-capable manifests in fallback priority order."""
    matching = [manifest for manifest in MANIFESTS if capability in manifest.capabilities]
    return tuple(sorted(matching, key=lambda manifest: (manifest.priority, manifest.id.value)))


def normalize_semrush_api_version(value: Any) -> str:
    """Normalize SemRush API version; unknown values fall back to ``auto``."""
    text = str(value or "auto").strip().casefold()
    return text if text in {"auto", "v4", "v3"} else "auto"
