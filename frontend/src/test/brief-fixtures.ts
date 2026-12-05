import type {
  AnalysisCluster,
  BriefPayload,
  ContentBrief,
  Recommendation,
} from "@/api/types";

export const briefPayload: BriefPayload = {
  target_keyword: "пластиковые окна под ключ",
  secondary_keywords: ["пластиковые окна цена", "окна пвх"],
  long_tail_keywords: ["пластиковые окна под ключ с установкой"],
  search_intent: "commercial",
  search_intent_reason: "Пользователь сравнивает подрядчиков и цены.",
  page_type: "service",
  url_slug: "/uslugi/plastikovye-okna",
  meta_title: "Пластиковые окна под ключ: цены и монтаж",
  meta_description: "Установка пластиковых окон под ключ: замер, монтаж и гарантия.",
  h1: "Пластиковые окна под ключ",
  outline: [
    {
      h2: "Цены и комплектации",
      h3: ["Стеклопакеты", "Фурнитура"],
      key_points: ["Показать вилку цен", "Указать сроки"],
      keywords_to_use: ["пластиковые окна цена"],
      word_count: 500,
    },
    {
      h2: "Этапы монтажа",
      h3: ["Замер", "Установка"],
      key_points: ["Пошаговый процесс"],
      keywords_to_use: ["монтаж пластиковых окон"],
      word_count: 400,
    },
  ],
  total_word_count: 1800,
  total_word_count_reason: "Средняя длина страниц топа — 1700–2000 слов.",
  entities_and_topics: ["ПВХ", "стеклопакет", "монтаж"],
  faq: [{ question: "Сколько длится монтаж?", answer_hint: "Указать 1–2 дня." }],
  competitor_analysis: [
    {
      domain: "site1.ru",
      position: 2,
      covers: "Цены и кейсы",
      weaknesses: "Нет сроков",
      improvement: "Добавить калькулятор",
    },
  ],
  differentiation: ["Показать калькулятор и сроки монтажа"],
  internal_links: [{ anchor: "остекление балкона", target_hint: "/uslugi/balkony" }],
  media_and_elements: ["Таблица цен", "Калькулятор"],
  eeat_signals: ["Сертификаты монтажников", "Примеры работ"],
  schema_markup: ["Service", "FAQPage"],
  checklist: ["Проверить title", "Добавить FAQ"],
};

export const completedBrief: ContentBrief = {
  id: 7,
  run_id: 20,
  project_id: 1,
  cluster_id: "cluster-1",
  target_keyword: briefPayload.target_keyword,
  page_type: "service",
  model: "deepseek-v4.1-flash",
  status: "success",
  error: null,
  error_code: null,
  payload: briefPayload,
  created_at: "2026-12-04T10:00:00Z",
};

export const pendingBrief: ContentBrief = {
  ...completedBrief,
  id: 8,
  status: "pending",
  payload: null,
};

export const conceptCluster: AnalysisCluster = {
  id: "cluster-1",
  name: "Купить окна",
  main_keyword: "купить окна",
  keywords: [{ keyword: "купить окна", volume: 12000, is_long_tail: false }],
  total_volume: 12000,
  dominant_intent: "commercial",
  avg_priority: 82,
  page_type: "landing",
  competitors_covering: ["site1.ru"],
  long_tail_keywords: [],
};

export const recommendation: Recommendation = {
  id: 3,
  status: "success",
  model: "deepseek-v4.1-flash",
  error: null,
  error_code: null,
  title: "Пластиковые окна под ключ: цены и монтаж",
  description: "Установка окон с гарантией.",
  h1: "Пластиковые окна под ключ",
  summary: "Ставка на прозрачные цены и сроки.",
  content_plan: null,
  competitor_insights: [
    {
      domain: "site1.ru",
      strengths: "Кейсы",
      weaknesses: "Нет цен",
      take: "Структура кейсов",
      avoid: "Перегруженное меню",
      title_suggestion: null,
      description_suggestion: null,
    },
  ],
  keyword_strategy: {
    primary: "пластиковые окна под ключ",
    secondary: ["пластиковые окна цена"],
    long_tail: ["окна под ключ с установкой"],
    excluded: [{ keyword: "окна бесплатно", reason: "Нецелевой запрос" }],
  },
  cluster_plan: [
    {
      cluster_id: "cluster-1",
      page_type: "landing",
      target_url_hint: "/uslugi/okna",
      priority: "high",
      rationale: "Кластер покрывает 40% спроса.",
    },
  ],
  quick_wins: ["Добавить цены в первом экране"],
  opportunity_plan: [
    {
      keyword: "ии агенты для маркетплейсов",
      volume: 1200,
      difficulty: 28,
      action: "new_page",
      target_cluster_id: "cluster-1",
      rationale: "Спрос есть, конкуренты не покрывают.",
    },
    {
      keyword: "автоматизация отчетов",
      volume: 300,
      difficulty: 72,
      action: "faq_block",
      target_cluster_id: null,
      rationale: "Лучше закрыть блоком FAQ.",
    },
    {
      keyword: "окна бесплатно",
      volume: null,
      difficulty: null,
      action: "skip",
      target_cluster_id: null,
      rationale: "Нецелевой запрос.",
    },
  ],
  created_at: "2026-12-04T10:00:00Z",
};
