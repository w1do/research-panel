import { QueryClient } from "@tanstack/react-query";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { CompetitorDiscoveryDetail, Module, Project } from "@/api/types";
import { queryKeys } from "@/api/query-keys";
import { renderWithProviders } from "@/test/test-utils";

import { CompetitorDiscoveryPanel } from "./competitor-discovery";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

const discovery: CompetitorDiscoveryDetail = {
  id: 5,
  project_id: 1,
  status: "success",
  mode: "semrush",
  error: null,
  source_statuses: {
    serpapi: { status: "success", items: 10 },
    keysso: { status: "success", items: 4 },
    semrush: { status: "error", items: 0, error: "SemRush недоступен" },
  },
  stats: { candidates: 2, auto_added: 1, suggestions: 1, valid_competitors: 3 },
  calibration: { weights: { serp_frequency: 0.45 }, threshold: 0.62, n_pos: 3, n_neg: 2, active: true },
  created_at: "2026-12-05T09:00:00Z",
  started_at: "2026-12-05T09:00:01Z",
  finished_at: "2026-12-05T09:00:05Z",
  candidates: [
    {
      id: 11,
      project_id: 1,
      discovery_id: 5,
      domain: "site1.ru",
      url: "https://site1.ru/",
      best_url: "https://site1.ru/services",
      score: 0.72,
      sources: ["serp", "keysso"],
      signals: {},
      reason: "В топе SERP по 4 запросам",
      status: "pending",
      created_at: "2026-12-05T09:00:04Z",
    },
    {
      id: 12,
      project_id: 1,
      discovery_id: 5,
      domain: "site2.ru",
      url: "https://site2.ru/",
      best_url: null,
      score: 0.91,
      sources: ["semrush"],
      signals: {},
      reason: "Сильный конкурент по SemRush",
      status: "auto_added",
      created_at: "2026-12-05T09:00:04Z",
    },
  ],
};

function moduleFixture(overrides: Partial<Module>): Module {
  return {
    id: "semrush",
    name: "SemRush",
    description: "",
    capabilities: ["competitors", "keywords"],
    priority: 10,
    enabled: true,
    configured: true,
    state: "ok",
    settings: [],
    last_check: null,
    cooldown_until: null,
    ...overrides,
  };
}

const defaultModules: Module[] = [
  moduleFixture({ id: "serpapi", name: "SerpAPI", capabilities: ["serp"] }),
  moduleFixture({ id: "keysso", name: "Keys.so", capabilities: ["keywords"] }),
  moduleFixture({ id: "semrush", name: "SemRush" }),
];

const project: Project = {
  id: 1,
  name: "Проект",
  description: "",
  region: null,
  city: null,
  language: "ru",
  serp_type: "organic",
  search_engine: "google",
  device: "desktop",
  competitor_criteria: null,
  site_url: "https://example.ru",
  site_domain: "example.ru",
  extra_features: {},
  main_query_id: 101,
  monitoring_enabled: false,
  created_at: "2026-12-01T09:00:00Z",
  updated_at: "2026-12-01T09:00:00Z",
  queries: [
    { id: 101, text: "разработка ии агентов", position: 0, is_main: true },
    { id: 102, text: "ии агенты для бизнеса", position: 1, is_main: false },
  ],
  last_run: null,
  competitors_count: 0,
  competitors_ready: false,
  warnings: [],
};

interface StubOptions {
  latest?: CompetitorDiscoveryDetail | null;
  start?: () => Response;
  accept?: (body: unknown) => Response;
  recalibrate?: () => Response;
  modules?: Module[];
  projects?: Project[];
}

function stubDiscovery(options: StubOptions = {}) {
  const calls: { method: string; url: string; body: unknown }[] = [];
  const latest = options.latest === undefined ? discovery : options.latest;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";
      const body = init?.body ? (JSON.parse(String(init.body)) as unknown) : undefined;
      calls.push({ method, url, body });
      if (url.endsWith("/competitors/discover")) {
        return options.start
          ? options.start()
          : jsonResponse({ ...discovery, candidates: undefined }, 202);
      }
      if (url.endsWith("/modules")) {
        return jsonResponse({ items: options.modules ?? defaultModules });
      }
      if (url.endsWith("/projects")) {
        return jsonResponse(options.projects ?? [project]);
      }
      if (url.endsWith("/competitors/discoveries/latest")) {
        return latest ? jsonResponse(latest) : jsonResponse({ error: { code: "not_found", message: "Нет", details: null } }, 404);
      }
      if (url.includes("/competitors/discoveries/5")) {
        return jsonResponse(latest ?? discovery);
      }
      if (url.endsWith("/candidates/accept")) {
        return options.accept
          ? options.accept(body)
          : jsonResponse({ added: [], invalid: [], duplicates: [], total: 3 });
      }
      if (url.endsWith("/candidates/reject")) {
        return jsonResponse({ rejected: 1 });
      }
      if (url.endsWith("/competitor-discovery/recalibrate")) {
        return options.recalibrate ? options.recalibrate() : jsonResponse(discovery);
      }
      return jsonResponse([]);
    }),
  );
  return calls;
}

describe("CompetitorDiscoveryPanel", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("показывает источники, статистику, предложения и авто-добавленных", async () => {
    stubDiscovery();
    renderWithProviders(<CompetitorDiscoveryPanel projectId={1} currentCount={3} />);

    await screen.findByText("Готово");
    await waitFor(() => expect(screen.getByText("site1.ru")).toBeInTheDocument());
    expect(screen.getByText("site2.ru")).toBeInTheDocument();
    expect(screen.getAllByText("SerpAPI").length).toBeGreaterThan(0);
    expect(screen.getByText("SemRush недоступен")).toBeInTheDocument();
    expect(screen.getByText("Кандидатов: 2")).toBeInTheDocument();
    expect(screen.getByText("Добавлены автоматически: 1")).toBeInTheDocument();
    expect(screen.getByText("https://site1.ru/services")).toBeInTheDocument();
    expect(screen.getByText("72%")).toBeInTheDocument();
    expect(screen.getByText("Режим: SemRush по запросу")).toBeInTheDocument();
    expect(
      screen.getByText("Калибровка: порог 62%, по 3 принятым / 2 отклонённым"),
    ).toBeInTheDocument();
  });

  it("принимает выбранных кандидатов", async () => {
    const calls = stubDiscovery();
    const user = userEvent.setup();
    renderWithProviders(<CompetitorDiscoveryPanel projectId={1} currentCount={3} />);

    await screen.findByText("Готово");
    const checkbox = await screen.findByRole("checkbox", { name: "Выбрать site1.ru" });
    await user.click(checkbox);
    const acceptButton = screen.getByRole("button", { name: "Добавить выбранные" });
    await waitFor(() => expect(acceptButton).toBeEnabled());
    await user.click(acceptButton);

    await waitFor(() => {
      const accept = calls.find((call) => call.url.endsWith("/candidates/accept"));
      expect(accept?.body).toEqual({ candidate_ids: [11] });
    });
  });

  it("показывает limit_exceeded при добавлении", async () => {
    stubDiscovery({
      accept: () =>
        jsonResponse(
          { error: { code: "limit_exceeded", message: "В проекте уже 30 конкурентов", details: null } },
          422,
        ),
    });
    const user = userEvent.setup();
    renderWithProviders(<CompetitorDiscoveryPanel projectId={1} currentCount={3} />);

    await screen.findByText("Готово");
    const checkbox = await screen.findByRole("checkbox", { name: "Выбрать site1.ru" });
    await user.click(checkbox);
    const acceptButton = screen.getByRole("button", { name: "Добавить выбранные" });
    await waitFor(() => expect(acceptButton).toBeEnabled());
    await user.click(acceptButton);

    expect(await screen.findByText(/В проекте уже 30 конкурентов/)).toBeInTheDocument();
  });

  it("при 409 подключается к уже идущему поиску", async () => {
    const calls = stubDiscovery({
      latest: null,
      start: () =>
        jsonResponse(
          { error: { code: "discovery_in_progress", message: "Уже идёт", details: { discovery_id: 5 } } },
          409,
        ),
    });
    const user = userEvent.setup();
    renderWithProviders(<CompetitorDiscoveryPanel projectId={1} currentCount={3} />);

    await user.click(await screen.findByRole("button", { name: "Найти конкурентов" }));
    expect(await screen.findByText("Готово")).toBeInTheDocument();
    expect(calls.some((call) => call.url.includes("/discoveries/5"))).toBe(true);
  });

  it("пересчитывает pending-кандидатов", async () => {
    const calls = stubDiscovery();
    const user = userEvent.setup();
    renderWithProviders(<CompetitorDiscoveryPanel projectId={1} currentCount={3} />);

    await screen.findByText("Калибровка: порог 62%, по 3 принятым / 2 отклонённым");
    await user.click(screen.getByRole("button", { name: "Пересчитать" }));

    await waitFor(() => {
      expect(calls.some((call) => call.url.endsWith("/competitor-discovery/recalibrate"))).toBe(
        true,
      );
    });
  });

  it("показывает режим, запрос, переключатель и включённые модули", async () => {
    stubDiscovery();
    renderWithProviders(<CompetitorDiscoveryPanel projectId={1} currentCount={3} />);

    expect(screen.getByRole("button", { name: "SemRush по запросу" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByRole("button", { name: "Все источники" })).toHaveAttribute(
      "aria-pressed",
      "false",
    );
    const queryInput = await screen.findByLabelText("Запрос для поиска");
    await waitFor(() => expect(queryInput).toHaveValue("разработка ии агентов"));
    expect(
      screen.getByRole("switch", {
        name: "Автоматически добавить ключи конкурентов в запросы проекта",
      }),
    ).toBeChecked();
    expect((await screen.findAllByText("Keys.so")).length).toBeGreaterThan(0);
    expect(screen.getByText(/Пусто — главный запрос проекта/)).toBeInTheDocument();
  });

  it("отправляет режим, запрос и include_keywords", async () => {
    const calls = stubDiscovery({ latest: null });
    const user = userEvent.setup();
    renderWithProviders(<CompetitorDiscoveryPanel projectId={1} currentCount={3} />);

    const queryInput = await screen.findByLabelText("Запрос для поиска");
    await waitFor(() => expect(queryInput).toHaveValue("разработка ии агентов"));
    await user.click(screen.getByRole("button", { name: "Все источники" }));
    await user.clear(queryInput);
    await user.type(queryInput, "свой запрос");
    await user.click(
      screen.getByRole("switch", {
        name: "Автоматически добавить ключи конкурентов в запросы проекта",
      }),
    );
    await user.click(screen.getByRole("button", { name: "Найти конкурентов" }));

    await waitFor(() => {
      const start = calls.find((call) => call.url.endsWith("/competitors/discover"));
      expect(start?.body).toEqual({
        mode: "combined",
        query: "свой запрос",
        include_keywords: false,
      });
    });
  });

  it("показывает добавленные ключевые слова и остаток лимита", async () => {
    stubDiscovery({
      latest: {
        ...discovery,
        stats: {
          ...discovery.stats,
          keywords: {
            status: "success",
            domains: 12,
            requests: 3,
            candidates: 40,
            added: 2,
            duplicates: 3,
            skipped_limit: 5,
            skipped_invalid: 1,
            remaining: 197,
            added_items: ["ключ первый", "ключ второй"],
          },
        },
      },
    });
    renderWithProviders(<CompetitorDiscoveryPanel projectId={1} currentCount={3} />);

    expect(await screen.findByText("Добавленные ключевые слова")).toBeInTheDocument();
    expect(screen.getByText("Добавлено: 2")).toBeInTheDocument();
    expect(screen.getByText("Дубли: 3")).toBeInTheDocument();
    expect(screen.getByText("Осталось до лимита 200: 197")).toBeInTheDocument();
    expect(screen.getByText("Пропущено по лимиту: 5")).toBeInTheDocument();
    expect(screen.getByText("Некорректных: 1")).toBeInTheDocument();
    expect(screen.getByText("ключ первый")).toBeInTheDocument();
    expect(screen.getByText("ключ второй")).toBeInTheDocument();
  });

  it("предупреждает, если SemRush выключен", async () => {
    stubDiscovery({
      latest: null,
      modules: defaultModules.map((module) =>
        module.id === "semrush"
          ? moduleFixture({ id: "semrush", name: "SemRush", enabled: false, state: "paused" })
          : module,
      ),
    });
    const user = userEvent.setup();
    renderWithProviders(<CompetitorDiscoveryPanel projectId={1} currentCount={3} />);

    expect(await screen.findByText("SemRush выключен")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Открыть Модули/ })).toHaveAttribute(
      "href",
      "/modules?project=1&tab=semrush",
    );
    expect(screen.getByRole("button", { name: "Найти конкурентов" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Искать по всем источникам" }));
    expect(screen.getByRole("button", { name: "Все источники" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByRole("button", { name: "Найти конкурентов" })).toBeEnabled();
  });

  it("после завершения поиска помечает запросы, конкурентов, модули и расходы устаревшими", async () => {
    const calls = stubDiscovery();
    const queryClient = new QueryClient({
      defaultOptions: {
        queries: { retry: false, gcTime: Number.POSITIVE_INFINITY },
        mutations: { retry: false },
      },
    });
    queryClient.setQueryData(queryKeys.competitors(1), []);
    queryClient.setQueryData(["projects", 1, "queries"], []);
    queryClient.setQueryData(["spend", "current"], {});
    renderWithProviders(<CompetitorDiscoveryPanel projectId={1} currentCount={3} />, {
      queryClient,
    });

    await screen.findByText("Готово");
    await waitFor(() => {
      expect(queryClient.getQueryState(queryKeys.competitors(1))?.isInvalidated).toBe(true);
      expect(queryClient.getQueryState(["projects", 1, "queries"])?.isInvalidated).toBe(true);
      expect(queryClient.getQueryState(["spend", "current"])?.isInvalidated).toBe(true);
      expect(calls.filter((call) => call.url.endsWith("/modules")).length).toBeGreaterThan(1);
    });
  });
});
