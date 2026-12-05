import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { CompetitorDiscoveryDetail } from "@/api/types";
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

interface StubOptions {
  latest?: CompetitorDiscoveryDetail | null;
  start?: () => Response;
  accept?: (body: unknown) => Response;
  recalibrate?: () => Response;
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
      if (url.endsWith("/competitors/discoveries/latest")) {
        return latest ? jsonResponse(latest) : jsonResponse({ error: { code: "not_found", message: "Нет", details: null } }, 404);
      }
      if (url.includes("/competitors/discoveries/5")) {
        return jsonResponse(discovery);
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
    expect(screen.getByText("SerpAPI")).toBeInTheDocument();
    expect(screen.getByText("SemRush недоступен")).toBeInTheDocument();
    expect(screen.getByText("Кандидатов: 2")).toBeInTheDocument();
    expect(screen.getByText("Добавлены автоматически: 1")).toBeInTheDocument();
    expect(screen.getByText("https://site1.ru/services")).toBeInTheDocument();
    expect(screen.getByText("72%")).toBeInTheDocument();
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
});

