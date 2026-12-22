import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { RunAnalysis } from "@/api/types";
import { renderWithProviders } from "@/test/test-utils";

import { AnalysisTab } from "./analysis-tab";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

const analysis: RunAnalysis = {
  query: "пластиковые окна",
  own_domain: "oursite.ru",
  own_position: 12,
  competitors: ["site1.ru", "site2.ru"],
  keywords: [
    {
      keyword: "купить окна",
      volume: 12000,
      difficulty: 60,
      intent: "commercial",
      is_long_tail: false,
      competitors_count: 2,
      coverage: { "site1.ru": 2, "site2.ru": 5 },
      own_position: null,
      priority_score: 88.5,
      priority: "high",
      reason: "Высокий спрос, сайта нет в выдаче.",
      relevance: 0.95,
      is_relevant: true,
      topic_fit: "core",
      cpc: 0.42,
      sources: ["semrush_fullsearch", "serp_related"],
      intents: ["commercial", "informational"],
      position_previous: 15,
      traffic: 900,
      serp_features: ["people_also_ask", "ai_overview"],
      trends: [45, 52, 60, 68, 70, 75, 80, 85, 88, 92, 95, 100],
    },
    {
      keyword: "монтаж окон",
      volume: 5400,
      difficulty: 35,
      intent: "commercial",
      is_long_tail: true,
      competitors_count: 1,
      coverage: { "site1.ru": 8 },
      own_position: 18,
      priority_score: 52,
      priority: "medium",
      reason: "Сайт ниже топ-10.",
      relevance: 0.2,
      is_relevant: false,
      topic_fit: "off",
      cpc: 0.18,
      sources: ["keysso_similar"],
    },
    {
      keyword: "окна отзывы",
      volume: 1200,
      difficulty: 20,
      intent: "informational",
      is_long_tail: true,
      competitors_count: 2,
      coverage: { "site1.ru": 3, "site2.ru": 9 },
      own_position: 12,
      priority_score: 40,
      priority: "low",
      reason: "Информационный запрос, низкий приоритет.",
      relevance: 0.8,
      is_relevant: true,
      topic_fit: "adjacent",
      cpc: null,
      sources: ["semrush_questions"],
    },
  ],
  gaps: [
    {
      keyword: "купить окна",
      volume: 12000,
      gap_type: "missing",
      priority_score: 88.5,
      priority: "high",
      own_position: null,
      best_competitor_position: 2,
      competitors_in_top: 2,
      covered_by: ["site1.ru", "site2.ru"],
      reason: "Сайта нет в выдаче, лидер конкурентов на 2-м месте.",
      own_url: null,
      competitor_url: "https://competitor.ru/okna",
      keyword_difficulty: 62,
      intents: ["commercial"],
      source: "semrush_gap",
    },
    {
      keyword: "монтаж окон",
      volume: 5400,
      gap_type: "weak",
      priority_score: 52,
      priority: "medium",
      own_position: 18,
      best_competitor_position: 8,
      competitors_in_top: 1,
      covered_by: ["site1.ru"],
      reason: "Сайт ниже топ-10.",
    },
    {
      keyword: "окна отзывы",
      volume: 1200,
      gap_type: "strong",
      priority_score: 40,
      priority: "low",
      own_position: 12,
      best_competitor_position: 3,
      competitors_in_top: 2,
      covered_by: ["site1.ru", "site2.ru"],
      reason: "Сайт в топ-20, но ниже лидера.",
    },
  ],
  clusters: [
    {
      id: "cluster-1",
      name: "Купить окна",
      main_keyword: "купить окна",
      keywords: [
        { keyword: "купить окна", volume: 12000, is_long_tail: false },
        { keyword: "монтаж окон", volume: 5400, is_long_tail: true },
      ],
      total_volume: 17400,
      dominant_intent: "commercial",
      avg_priority: 74,
      page_type: "landing",
      competitors_covering: ["site1.ru", "site2.ru"],
      long_tail_keywords: ["монтаж окон"],
      target_pages: [
        {
          url: "https://oursite.ru/uslugi/okna",
          organic_traffic: 1500,
          traffic_percent: 12.5,
          intent_breakdown: { commercial: 3 },
        },
      ],
      cannibalization: [
        {
          url: "https://oursite.ru/okna",
          keywords: ["купить окна"],
        },
      ],
    },
  ],
  coverage_matrix: {
    keywords: ["купить окна", "монтаж окон"],
    domains: ["site1.ru", "site2.ru"],
    own_domain: "oursite.ru",
    rows: [
      {
        keyword: "купить окна",
        positions: { "oursite.ru": 12, "site1.ru": 2, "site2.ru": 5 },
      },
      {
        keyword: "монтаж окон",
        positions: { "oursite.ru": 18, "site1.ru": 8, "site2.ru": null },
      },
    ],
  },
  serp_patterns: {
    top_size: 10,
    avg_title_length: 54,
    median_title_length: 55,
    avg_description_length: 148,
    median_description_length: 150,
    frequent_title_terms: [{ term: "окна", count: 6 }],
    commercial_share: 0.7,
    informational_share: 0.3,
    page_types: { main: 2, service: 5, category: 2, article: 1 },
    keyword_in_title_share: 0.6,
    repeated_domains: ["site1.ru"],
    questions: ["Сколько стоят окна?"],
    related_searches: ["окна цена"],
    serp_features: ["people_also_ask", "ai_overview"],
    paa_present: true,
    ai_overview_present: true,
  },
  summary: {
    total_keywords: 3,
    gaps_count: 3,
    clusters_count: 1,
    high_priority_count: 1,
    competitors_count: 2,
    insights: ["Собран 1 высокоприоритетный кластер."],
    excluded_count: 1,
    untapped_count: 2,
  },
  excluded_keywords: [
    { keyword: "чужая компания", volume: 300, reason: "navigational_brand" },
  ],
  pipeline: [
    { name: "demand", source: "semrush", status: "success", items: 412, duration_ms: 1840, notes: "сиды: окна" },
    { name: "serp", source: "serpapi", status: "success", items: 10, duration_ms: 940, notes: null },
    { name: "competitors", source: "keysso+semrush", status: "partial", items: 14, duration_ms: 2300, notes: "SemRush без части доменов" },
    { name: "final", source: "internal", status: "success", items: 3, duration_ms: 120, notes: "3 разрыва" },
  ],
  quick_wins: [
    {
      keyword: "монтаж окон",
      position: 14,
      position_previous: 18,
      url: "https://oursite.ru/okna",
      volume: 5400,
      source: "semrush",
    },
  ],
  opportunities: [
    {
      keyword: "ии агенты для маркетплейсов",
      volume: 1200,
      relevance: 0.68,
      intent: "commercial",
      priority: "high",
      priority_score: 76,
      sources: ["semrush_fullsearch", "serp_related"],
      reason: "Спрос есть, конкуренты не покрывают.",
      difficulty: 28,
      cpc: 0.55,
    },
    {
      keyword: "автоматизация отчетов",
      volume: 300,
      relevance: 0.52,
      intent: "informational",
      priority: "low",
      priority_score: 30,
      sources: ["semrush_questions"],
      reason: "Информационный запрос без покрытия.",
      difficulty: 72,
      cpc: null,
    },
  ],
};

function stubAnalysisApi(data: RunAnalysis = analysis) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/api/runs/20/analysis")) return jsonResponse(data);
      return jsonResponse({ error: { code: "not_found", message: "Not found", details: null } }, 404);
    }),
  );
}

describe("AnalysisTab", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("показывает путь данных из четырёх этапов", async () => {
    stubAnalysisApi();
    renderWithProviders(<AnalysisTab runId={20} enabled active={false} />);

    expect(await screen.findByText("Путь данных")).toBeInTheDocument();
    expect(screen.getByText("Спрос")).toBeInTheDocument();
    expect(screen.getByText("Выдача")).toBeInTheDocument();
    expect(screen.getByText("Конкуренты")).toBeInTheDocument();
    expect(screen.getByText("Итог")).toBeInTheDocument();
    expect(screen.getByText(/412 ·/)).toBeInTheDocument();
    expect(screen.getByText("Частично")).toBeInTheDocument();
    expect(screen.getByText("Keys.so + SemRush")).toBeInTheDocument();
  });

  it("фильтрует свободный спрос и создаёт бриф по ключу", async () => {
    stubAnalysisApi();
    const onCreateBriefKeyword = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(
      <AnalysisTab
        runId={20}
        enabled
        active={false}
        onCreateBriefKeyword={onCreateBriefKeyword}
      />,
    );

    await screen.findByText("купить окна");
    await user.click(screen.getByRole("tab", { name: /^Свободный спрос/ }));
    expect(await screen.findByText("ии агенты для маркетплейсов")).toBeInTheDocument();
    expect(screen.getByText("автоматизация отчетов")).toBeInTheDocument();

    const intentSelect = screen.getByRole("combobox", {
      name: "Фильтр свободного спроса по интенту",
    });
    await user.click(intentSelect);
    await user.click(await screen.findByRole("option", { name: "Информационный" }));
    expect(screen.getByText("автоматизация отчетов")).toBeInTheDocument();
    expect(screen.queryByText("ии агенты для маркетплейсов")).not.toBeInTheDocument();

    await user.click(screen.getByRole("combobox", { name: "Фильтр свободного спроса по интенту" }));
    await user.click(await screen.findByRole("option", { name: "Все интенты" }));
    const minVolume = screen.getByLabelText("Минимальный объём");
    await user.type(minVolume, "1000");
    expect(screen.getByText("ии агенты для маркетплейсов")).toBeInTheDocument();
    expect(screen.queryByText("автоматизация отчетов")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Бриф: ии агенты для маркетплейсов/ }));
    expect(onCreateBriefKeyword).toHaveBeenCalledWith("ии агенты для маркетплейсов");
  });

  it("показывает Kd, CPC и источники в таблице ключей", async () => {
    stubAnalysisApi();
    const user = userEvent.setup();
    renderWithProviders(<AnalysisTab runId={20} enabled active={false} />);

    await screen.findByText("купить окна");
    await user.click(screen.getByRole("tab", { name: /^Ключи/ }));

    expect(await screen.findByRole("button", { name: /Сортировать по «Kd»/ })).toBeInTheDocument();
    expect(screen.getByText("CPC")).toBeInTheDocument();
    expect(screen.getByText("0,42 $")).toBeInTheDocument();
    expect(screen.getByText("SemRush широкое")).toBeInTheDocument();
  });

  it("не падает на старых данных без pipeline и opportunities", async () => {
    const legacy = {
      ...analysis,
      pipeline: undefined,
      opportunities: undefined,
      summary: { ...analysis.summary, untapped_count: undefined },
      keywords: analysis.keywords.map((item) => ({ ...item, cpc: undefined, sources: undefined })),
    };
    stubAnalysisApi(legacy);
    const user = userEvent.setup();
    renderWithProviders(<AnalysisTab runId={20} enabled active={false} />);

    expect(await screen.findByText("Как система получила эти данные")).toBeInTheDocument();
    expect(screen.queryByText("Путь данных")).not.toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: /^Свободный спрос/ }));
    expect(await screen.findByText("Свободный спрос не найден")).toBeInTheDocument();
  });

  it("показывает сводку, выводы и инструкцию по контенту", async () => {
    stubAnalysisApi();
    renderWithProviders(<AnalysisTab runId={20} enabled active={false} />);

    expect(await screen.findByText("Детерминированный анализ")).toBeInTheDocument();
    expect(screen.getByText("Собран 1 высокоприоритетный кластер.")).toBeInTheDocument();
    expect(screen.getByText("Как строить контент")).toBeInTheDocument();
    expect(screen.getByText("Возьмите кластер с высоким приоритетом")).toBeInTheDocument();
    expect(screen.getByText("Сгенерируйте бриф")).toBeInTheDocument();
    expect(screen.getByText("Gaps")).toBeInTheDocument();
    expect(await screen.findByText("купить окна")).toBeInTheDocument();
  });

  it("фильтрует gaps по приоритету и типу разрыва", async () => {
    stubAnalysisApi();
    const user = userEvent.setup();
    renderWithProviders(<AnalysisTab runId={20} enabled active={false} />);

    expect(await screen.findByText("купить окна")).toBeInTheDocument();
    expect(screen.getByText("монтаж окон")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Высокий" }));
    expect(screen.getByText("купить окна")).toBeInTheDocument();
    expect(screen.queryByText("монтаж окон")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Все типы" }));
    await user.click(screen.getByRole("button", { name: "Нет в выдаче" }));
    expect(screen.getByText("купить окна")).toBeInTheDocument();
    expect(screen.queryByText("окна отзывы")).not.toBeInTheDocument();
  });

  it("показывает матрицу покрытия с выделенной колонкой своего сайта", async () => {
    stubAnalysisApi();
    const user = userEvent.setup();
    renderWithProviders(<AnalysisTab runId={20} enabled active={false} />);

    await screen.findByText("купить окна");
    await user.click(screen.getByRole("tab", { name: /^Матрица/ }));

    const table = await screen.findByRole("table");
    expect(within(table).getByText("oursite.ru")).toBeInTheDocument();
    expect(within(table).getByText("site1.ru")).toBeInTheDocument();
    expect(within(table).getByText("12")).toBeInTheDocument();
    expect(within(table).getByText("18")).toBeInTheDocument();
    expect(screen.getByText("1–3")).toBeInTheDocument();
  });

  it("разворачивает покрытие ключа по доменам", async () => {
    stubAnalysisApi();
    const user = userEvent.setup();
    renderWithProviders(<AnalysisTab runId={20} enabled active={false} />);

    await screen.findByText("купить окна");
    await user.click(screen.getByRole("tab", { name: /^Ключи/ }));
    await user.click(
      await screen.findByRole("button", { name: "Покрытие: купить окна" }),
    );

    expect(await screen.findByText("Покрытие по доменам")).toBeInTheDocument();
    expect(screen.getByText("site2.ru")).toBeInTheDocument();
    expect(screen.getByText("наш сайт")).toBeInTheDocument();
  });

  it("показывает смежные ключи и фильтрует по topic_fit", async () => {
    stubAnalysisApi();
    const user = userEvent.setup();
    renderWithProviders(<AnalysisTab runId={20} enabled active={false} />);

    await screen.findByText("купить окна");
    await user.click(screen.getByRole("tab", { name: /^Ключи/ }));
    expect(await screen.findByText("смежный")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Смежные" }));
    expect(screen.getByText("окна отзывы")).toBeInTheDocument();
    expect(screen.queryByText("купить окна")).not.toBeInTheDocument();
  });

  it("показывает интенты, тренд, трафик, прошлую позицию и SERP-бейджи ключей", async () => {
    stubAnalysisApi();
    const user = userEvent.setup();
    renderWithProviders(<AnalysisTab runId={20} enabled active={false} />);

    await screen.findByText("купить окна");
    await user.click(screen.getByRole("tab", { name: /^Ключи/ }));

    expect(await screen.findByText("Тренд")).toBeInTheDocument();
    expect(screen.getByText("Трафик")).toBeInTheDocument();
    expect(screen.getByText("было 15")).toBeInTheDocument();
    expect(screen.getByText("AI Overview")).toBeInTheDocument();
    expect(screen.getAllByText("PAA").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Коммерческий").length).toBeGreaterThan(1);
    expect(screen.getAllByText("Информационный").length).toBeGreaterThan(0);
  });

  it("показывает разрывы с URL, Kd, интентами и источником", async () => {
    stubAnalysisApi();
    renderWithProviders(<AnalysisTab runId={20} enabled active={false} />);

    expect(await screen.findByText("купить окна")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /competitor\.ru\/okna/ })).toBeInTheDocument();
    expect(screen.getByText("SemRush Gap")).toBeInTheDocument();
    expect(screen.getByText("62")).toBeInTheDocument();
    expect(screen.getAllByText("Снимок").length).toBeGreaterThan(0);
  });

  it("показывает быстрые победы и целевые страницы кластера", async () => {
    stubAnalysisApi();
    const user = userEvent.setup();
    renderWithProviders(<AnalysisTab runId={20} enabled active={false} />);

    await screen.findByText("купить окна");
    await user.click(screen.getByRole("tab", { name: /^Быстрые победы/ }));
    expect(await screen.findByText("монтаж окон")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /oursite\.ru\/okna/ })).toBeInTheDocument();
    expect(screen.getByText("Было")).toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: /^Кластеры/ }));
    await user.click(await screen.findByRole("button", { name: /Купить окна/ }));
    expect(await screen.findByText("Целевые страницы")).toBeInTheDocument();
    expect(screen.getByText("Возможная каннибализация")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /oursite\.ru\/uslugi\/okna/ })).toBeInTheDocument();
    expect(screen.getAllByText("купить окна").length).toBeGreaterThan(0);
  });

  it("показывает агрегат SERP-фич SemRush", async () => {
    stubAnalysisApi();
    const user = userEvent.setup();
    renderWithProviders(<AnalysisTab runId={20} enabled active={false} />);

    await screen.findByText("купить окна");
    await user.click(screen.getByRole("tab", { name: /^SERP/ }));

    expect(await screen.findByText("SERP-фичи SemRush")).toBeInTheDocument();
    expect(screen.getByText("PAA: есть")).toBeInTheDocument();
    expect(screen.getByText("AI Overview: есть")).toBeInTheDocument();
  });

  it("по умолчанию скрывает нерелевантные ключи и показывает отсеянные с причиной", async () => {
    stubAnalysisApi();
    const user = userEvent.setup();
    renderWithProviders(<AnalysisTab runId={20} enabled active={false} />);

    await screen.findByText("купить окна");
    await user.click(screen.getByRole("tab", { name: /^Ключи/ }));
    expect(await screen.findByText("купить окна")).toBeInTheDocument();
    expect(screen.queryByText("монтаж окон")).not.toBeInTheDocument();
    expect(screen.getByText("95%")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Только релевантные" }));
    expect(await screen.findByText("монтаж окон")).toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: /^Отсеяно/ }));
    expect(await screen.findByText("чужая компания")).toBeInTheDocument();
    expect(screen.getAllByText("Чужой бренд, навигация").length).toBeGreaterThan(0);
  });
});
