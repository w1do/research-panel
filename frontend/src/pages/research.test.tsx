import { screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Project } from "@/api/types";
import { renderWithProviders } from "@/test/test-utils";

import { ResearchPage } from "./research";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function buildProject(overrides: Partial<Project> = {}): Project {
  return {
    id: 1,
    name: "Новостройки Сочи",
    description: "Продвижение жилых комплексов",
    region: "ru",
    city: "Сочи",
    language: "ru",
    serp_type: "organic",
    search_engine: "google",
    device: "desktop",
    competitor_criteria: null,
    site_url: "https://oursite.ru",
    site_domain: "oursite.ru",
    extra_features: {},
    main_query_id: 1,
    monitoring_enabled: false,
    created_at: "2026-11-01T09:00:00Z",
    updated_at: "2026-12-01T09:00:00Z",
    queries: [{ id: 1, text: "купить квартиру в Сочи", position: 1, is_main: true }],
    last_run: null,
    competitors_count: 4,
    competitors_ready: false,
    warnings: [],
    ...overrides,
  };
}

function stubResearchApi(project: Project) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/api/projects")) return jsonResponse([project]);
      if (url.includes("/runs")) return jsonResponse([]);
      return jsonResponse([]);
    }),
  );
}

describe("ResearchPage: конкуренты не блокируют ресерч", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("показывает предупреждение и оставляет запуск активным при competitors_ready=false", async () => {
    stubResearchApi(buildProject({ competitors_ready: false, competitors_count: 4 }));
    renderWithProviders(<ResearchPage />, { route: "/research?project=1" });

    expect(await screen.findByRole("button", { name: "Запустить ресерч" })).toBeInTheDocument();
    expect(
      screen.getByText(/Меньше 10 конкурентов — анализ будет неполным\. Сейчас 4\./),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Запустить ресерч" })).toBeEnabled();
    expect(screen.queryByText(/Для анализа нужно минимум/)).not.toBeInTheDocument();
  });

  it("не показывает предупреждение при competitors_ready=true", async () => {
    stubResearchApi(buildProject({ competitors_ready: true, competitors_count: 12 }));
    renderWithProviders(<ResearchPage />, { route: "/research?project=1" });

    expect(await screen.findByRole("button", { name: "Запустить ресерч" })).toBeInTheDocument();
    expect(screen.queryByText(/Меньше 10 конкурентов/)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Запустить ресерч" })).toBeEnabled();
  });
});
