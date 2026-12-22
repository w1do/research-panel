import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { RunAnalysis } from "@/api/types";
import { completedBrief } from "@/test/brief-fixtures";
import { renderWithProviders } from "@/test/test-utils";

import { BriefView } from "./brief-view";

describe("BriefView", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("рендерит документ брифа и локальный чек-лист", async () => {
    const user = userEvent.setup();
    renderWithProviders(<BriefView brief={completedBrief} projectId={1} />);

    expect(screen.getAllByText("Пластиковые окна под ключ").length).toBeGreaterThan(0);
    expect(screen.getByText("Цены и комплектации")).toBeInTheDocument();
    expect(screen.getByText("Сколько длится монтаж?")).toBeInTheDocument();
    expect(screen.getByText("site1.ru")).toBeInTheDocument();
    expect(screen.getByText("Скопировать как Markdown")).toBeInTheDocument();
    expect(screen.getByText("Скачать .md")).toBeInTheDocument();

    const checkbox = screen.getAllByRole("checkbox")[0];
    expect(checkbox).not.toBeChecked();
    await user.click(checkbox);
    expect(checkbox).toBeChecked();
  });

  it("копирует бриф как Markdown", async () => {
    const user = userEvent.setup();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText },
    });
    renderWithProviders(<BriefView brief={completedBrief} projectId={1} />);

    await user.click(screen.getByRole("button", { name: "Скопировать как Markdown" }));

    expect(writeText).toHaveBeenCalledWith(expect.stringContaining("# Бриф:"));
    expect(writeText).toHaveBeenCalledWith(expect.stringContaining("## Структура"));
  });

  it("показывает контекст брифа: метрики ключа и SERP-фичи", () => {
    const analysis: RunAnalysis = {
      query: "пластиковые окна под ключ",
      own_domain: "own.ru",
      own_position: 3,
      competitors: ["site1.ru"],
      keywords: [
        {
          keyword: "пластиковые окна под ключ",
          volume: 12000,
          difficulty: 47,
          intent: "commercial",
          is_long_tail: false,
          competitors_count: 1,
          coverage: { "site1.ru": 2 },
          own_position: 3,
          priority_score: 80,
          priority: "high",
          reason: "Высокий спрос.",
          cpc: 0.42,
          intents: ["commercial"],
          position_previous: 5,
          traffic: 450,
          serp_features: ["people_also_ask"],
          trends: [50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100, 90],
        },
      ],
      gaps: [],
      clusters: [],
      coverage_matrix: {
        keywords: [],
        domains: ["site1.ru"],
        own_domain: "own.ru",
        rows: [],
      },
      serp_patterns: {
        top_size: 10,
        avg_title_length: 54,
        median_title_length: 55,
        avg_description_length: 148,
        median_description_length: 150,
        frequent_title_terms: [],
        commercial_share: 0.7,
        informational_share: 0.3,
        page_types: {},
        keyword_in_title_share: 0.6,
        repeated_domains: [],
        questions: [],
        related_searches: [],
        serp_features: ["people_also_ask"],
        paa_present: true,
        ai_overview_present: false,
      },
      summary: {
        total_keywords: 1,
        gaps_count: 0,
        clusters_count: 0,
        high_priority_count: 1,
        competitors_count: 1,
        insights: [],
      },
    };
    renderWithProviders(
      <BriefView brief={completedBrief} projectId={1} analysis={analysis} />,
    );

    expect(screen.getByText("Контекст брифа")).toBeInTheDocument();
    expect(screen.getByText("PAA: есть")).toBeInTheDocument();
    expect(screen.getByText("AI Overview: нет")).toBeInTheDocument();
    expect(screen.getByText("было 5")).toBeInTheDocument();
    expect(screen.getByText("47")).toBeInTheDocument();
    expect(screen.getByText("450")).toBeInTheDocument();
  });

  it("показывает ошибку invalid_response с сохранённым ответом и повтором", async () => {
    const onRetry = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(
      <BriefView
        brief={{
          ...completedBrief,
          status: "error",
          payload: null,
          error_code: "invalid_response",
          error: '{"raw":"ответ модели"}',
        }}
        projectId={1}
        onRetry={onRetry}
      />,
    );

    expect(screen.getByText("Модель вернула некорректный ответ")).toBeInTheDocument();
    expect(screen.getByText(/\{"raw":"ответ модели"\}/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Повторить" }));
    expect(onRetry).toHaveBeenCalled();
  });
});
