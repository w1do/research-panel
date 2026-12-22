import type { ModuleCapability, RunStatus, ServiceName, SourceKey } from "@/api/types";

export const COMPETITOR_LIMITS = { min: 10, max: 30 } as const;
export const QUERY_LIMITS = { max: 200 } as const;

export const DEFAULT_MODEL = "deepseek-v4.1-flash";

export const SOURCE_LABELS: Record<SourceKey, string> = {
  serpapi: "SerpAPI",
  keysso: "Keys.so",
  semrush: "SemRush",
  llm: "LLM",
};

export const SOURCE_ORDER: SourceKey[] = ["serpapi", "keysso", "semrush", "llm"];

export const SERVICE_LABELS: Record<ServiceName, string> = {
  serpapi: "SerpAPI",
  keysso: "Keys.so",
  semrush: "SemRush",
  llm: "LLM",
};

export const SERVICE_META: Record<
  ServiceName,
  { title: string; description: string; defaultBaseUrl: string; hint: string }
> = {
  serpapi: {
    title: "SerpAPI",
    description: "Выдача, позиции, тайтлы и дескрипшены конкурентов.",
    defaultBaseUrl: "https://serpapi.com",
    hint: "Ключ из личного кабинета SerpAPI. Используется для каждого прогона.",
  },
  keysso: {
    title: "Keys.so",
    description: "Семантика, частотность, хвосты и упущенные ключи.",
    defaultBaseUrl: "https://api.keys.so",
    hint: "Ключ API Keys.so. Без него источник семантики будет отключён.",
  },
  semrush: {
    title: "SemRush",
    description: "Ключи конкурентов и дополнительные срезы семантики.",
    defaultBaseUrl: "https://api.semrush.com",
    hint: "Ключ SemRush Analytics API. Проверьте лимит запросов тарифа.",
  },
  llm: {
    title: "LLM",
    description: "Рекомендации по тайтлу, дескрипшену и плану контента.",
    defaultBaseUrl: "https://opencode.go/v1",
    hint: "OpenAI-совместимый endpoint. Модель можно менять без перезапуска.",
  },
};

export const MODULE_CAPABILITIES: ModuleCapability[] = [
  "serp",
  "demand",
  "keywords",
  "competitors",
  "related",
  "questions",
  "llm",
  "insights",
];

export const MODULE_CAPABILITY_LABELS: Record<ModuleCapability, string> = {
  serp: "Выдача",
  demand: "Спрос",
  keywords: "Ключи",
  competitors: "Конкуренты",
  related: "Похожие",
  questions: "Вопросы",
  llm: "Рекомендации",
  insights: "Инсайты",
};

export const RUN_STATUS_LABELS: Record<RunStatus, string> = {
  pending: "В очереди",
  running: "Выполняется",
  success: "Успешно",
  partial: "Частично",
  error: "Ошибка",
};

export const ACTIVE_RUN_STATUSES: RunStatus[] = ["pending", "running"];
