export const SERP_FEATURE_LABELS: Record<string, string> = {
  people_also_ask: "PAA",
  paa: "PAA",
  "people-also-ask": "PAA",
  ai_overview: "AI Overview",
  "ai-overview": "AI Overview",
  sitelinks: "Сайтлинки",
  featured_snippet: "Избранный сниппет",
  local_pack: "Локальная выдача",
  images: "Картинки",
  videos: "Видео",
  reviews: "Отзывы",
  top_stories: "Новости",
  knowledge_panel: "Панель знаний",
  faq: "FAQ",
  ads: "Реклама",
  shopping: "Товары",
  twitter: "Соцсети",
  recipes: "Рецепты",
  carousel: "Карусель",
  amp: "AMP",
  instant_answer: "Мгновенный ответ",
};

export function serpFeatureLabel(code: string): string {
  const normalized = code.trim().toLowerCase();
  return SERP_FEATURE_LABELS[normalized] ?? code;
}

export function hasPaa(features: string[] | undefined | null): boolean {
  if (!features) return false;
  return features.some((code) => {
    const normalized = code.trim().toLowerCase();
    return normalized === "paa" || normalized === "people_also_ask" || normalized === "people-also-ask";
  });
}

export function hasAiOverview(features: string[] | undefined | null): boolean {
  if (!features) return false;
  return features.some((code) => {
    const normalized = code.trim().toLowerCase();
    return normalized === "ai_overview" || normalized === "ai-overview";
  });
}

export function semrushSourceLabel(source: string | null | undefined): string {
  return source === "semrush" ? "SemRush" : "сохранено";
}

const INTENT_LABELS: Record<string, string> = {
  commercial: "Коммерческий",
  transactional: "Готов купить",
  informational: "Информационный",
  navigational: "Навигационный",
};

export function intentLabel(intent: string): string {
  return INTENT_LABELS[intent] ?? intent;
}

export function formatMonthLabel(month: string | null | undefined): string {
  if (!month) return "—";
  const match = /^(\d{4})-(\d{2})$/.exec(month);
  if (!match) return month;
  const date = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, 1));
  if (Number.isNaN(date.getTime())) return month;
  return new Intl.DateTimeFormat("ru-RU", { month: "short", year: "numeric", timeZone: "UTC" }).format(date);
}

export const SPEND_OPERATION_LABELS: Record<string, string> = {
  domain_organic: "Ключи домена (v3)",
  domain_organic_organic: "Конкуренты домена (v3)",
  phrase_organic: "Ключи URL (v3)",
  phrase_fullsearch: "Широкое соответствие (v3)",
  phrase_related: "Похожие ключи (v3)",
  phrase_questions: "Вопросы (v3)",
  phrase_this: "Метрики ключа (v3)",
  check: "Проверка ключа (v3)",
  v4_keyword_metrics: "Метрики ключей v4",
  v4_domain_summaries: "Обзор домена v4",
  v4_domain_trend: "История домена v4",
  v4_backlinks_overview: "Бэклинки домена v4",
  v4_keyword_gap: "Keyword Gap v4",
  v4_domain_pages: "Страницы домена v4",
  v4_domain_keywords: "Ключи домена v4",
  v4_keyword_changes: "Изменения ключей v4",
  v4_page_changes: "Изменения страниц v4",
  v4_serp_results: "SERP-выдача v4",
  v4_keyword_ideas_broad: "Идеи ключей v4",
  v4_keyword_ideas_related: "Похожие идеи v4",
  v4_domain_competitors: "Конкуренты домена v4",
  v4_check: "Проверка ключа v4",
  request: "Запрос",
  search: "Поиск",
  autocomplete: "Подсказки",
  account: "Аккаунт",
  organic: "Органика",
  organic_concurents: "Конкуренты",
  dashboard: "Дашборд",
  similar: "Похожие",
  limits: "Лимиты",
  chat: "Генерация",
  models: "Модели",
  usage: "Использование",
};

export function spendOperationLabel(operation: string): string {
  return SPEND_OPERATION_LABELS[operation] ?? operation;
}
