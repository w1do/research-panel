import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Project } from "@/api/types";
import { renderWithProviders } from "@/test/test-utils";

import { ProjectCard } from "./project-card";

const project: Project = {
  id: 7,
  name: "Новостройки Сочи",
  description: "Продвижение жилых комплексов у моря",
  region: "Краснодарский край",
  city: "Сочи",
  language: "ru",
  serp_type: "organic",
  search_engine: "google",
  device: "desktop",
  competitor_criteria: "Только застройщики",
  site_url: "https://oursite.ru",
  site_domain: "oursite.ru",
  extra_features: {},
  warnings: [],
  monitoring_enabled: true,
  main_query_id: 1,
  queries: [
    { id: 1, text: "купить квартиру в Сочи", position: 1, is_main: true },
    { id: 2, text: "новостройки Сочи", position: 2, is_main: false },
  ],
  competitors_count: 12,
  competitors_ready: true,
  last_run: {
    id: 10,
    project_id: 7,
    kind: "research",
    status: "success",
    query_id: 1,
    query_text: "купить квартиру в Сочи",
    created_at: "2026-12-01T09:00:00Z",
    started_at: "2026-12-01T09:00:00Z",
    finished_at: "2026-12-01T09:02:00Z",
    error: null,
    parent_run_id: null,
    triggered_by: "ui",
  },
  created_at: "2026-11-01T09:00:00Z",
  updated_at: "2026-12-01T09:02:00Z",
};

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      async () =>
        new Response(JSON.stringify([]), {
          status: 200,
          headers: { "content-type": "application/json" },
        }),
    ),
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("ProjectCard", () => {
  it("показывает проект, метрики и статус последнего прогона", () => {
    renderWithProviders(
      <ProjectCard
        project={project}
        onEdit={vi.fn()}
        onDelete={vi.fn()}
        onToggleMonitoring={vi.fn()}
      />,
    );

    expect(screen.getByRole("heading", { name: "Новостройки Сочи" })).toBeInTheDocument();
    expect(screen.getByText("Продвижение жилых комплексов у моря")).toBeInTheDocument();
    expect(screen.getByText("oursite.ru")).toBeInTheDocument();
    expect(screen.getByText("Сочи, Краснодарский край")).toBeInTheDocument();
    expect(screen.getByText(/Google/)).toBeInTheDocument();
    expect(screen.getByText("RU")).toBeInTheDocument();
    expect(screen.getByText("Успешно")).toBeInTheDocument();
    expect(screen.getByRole("switch", { name: "Мониторинг проекта Новостройки Сочи" })).toBeChecked();

    const stats = screen.getByText("Запросы").closest(".mt-5");
    expect(stats).toHaveTextContent("2");
    expect(stats).toHaveTextContent("12");
  });

  it("передаёт новое значение тумблера мониторинга", async () => {
    const user = userEvent.setup();
    const onToggleMonitoring = vi.fn();
    renderWithProviders(
      <ProjectCard
        project={project}
        onEdit={vi.fn()}
        onDelete={vi.fn()}
        onToggleMonitoring={onToggleMonitoring}
      />,
    );

    await user.click(
      screen.getByRole("switch", { name: "Мониторинг проекта Новостройки Сочи" }),
    );
    expect(onToggleMonitoring).toHaveBeenCalledWith(false);
  });
});
