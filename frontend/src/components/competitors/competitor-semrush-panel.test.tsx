import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { DomainBacklinks, DomainOverview } from "@/api/types";
import { renderWithProviders } from "@/test/test-utils";

import { CompetitorSemrushPanel } from "./competitor-semrush-panel";

const overview: DomainOverview = {
  domain: "competitor.ru",
  latest: {
    month: "2026-12",
    rank: 12,
    organic_positions: 4500,
    organic_traffic: 120000,
    positions_top3: 120,
    positions_top4_10: 450,
    positions_top11_20: 600,
    new_keywords: 80,
    lost_keywords: 30,
    branded_traffic: 15000,
  },
  history: [
    {
      month: "2026-11",
      rank: 15,
      organic_positions: 4200,
      organic_traffic: 110000,
      positions_top3: 100,
      positions_top4_10: 420,
      positions_top11_20: 580,
      new_keywords: 70,
      lost_keywords: 35,
      branded_traffic: 14000,
    },
    {
      month: "2026-12",
      rank: 12,
      organic_positions: 4500,
      organic_traffic: 120000,
      positions_top3: 120,
      positions_top4_10: 450,
      positions_top11_20: 600,
      new_keywords: 80,
      lost_keywords: 30,
      branded_traffic: 15000,
    },
  ],
  fetched_at: "2026-12-20T10:00:00Z",
  source: "semrush",
  warnings: [],
  total: null,
};

const backlinks: DomainBacklinks = {
  domain: "competitor.ru",
  score: 42.5,
  backlinks_count: 1200,
  domains_count: 150,
  follows: 900,
  nofollows: 300,
  new_backlinks: 45,
  lost_backlinks: 10,
  fetched_at: "2026-12-20T10:05:00Z",
  source: "semrush",
  warnings: [],
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function stubSemrushApi(options: {
  overview?: DomainOverview | null;
  backlinks?: DomainBacklinks | null;
  status?: number;
} = {}) {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = typeof input === "string" ? input : input.toString();
      calls.push(url);
      if (options.status && options.status >= 400) {
        return jsonResponse(
          {
            error: {
              code: "module_not_available",
              message: "Модуль SemRush не включён или не настроен",
              details: null,
            },
          },
          options.status,
        );
      }
      if (url.includes("/overview")) {
        return jsonResponse(options.overview ?? overview);
      }
      if (url.includes("/backlinks")) {
        return jsonResponse(options.backlinks ?? backlinks);
      }
      return jsonResponse({ error: { code: "not_found", message: "Нет", details: null } }, 404);
    }),
  );
  return calls;
}

describe("CompetitorSemrushPanel", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("показывает обзор домена, историю и бэклинки", async () => {
    stubSemrushApi();
    renderWithProviders(
      <CompetitorSemrushPanel projectId={1} domain="competitor.ru" onClose={vi.fn()} />,
    );

    expect(await screen.findByRole("heading", { name: "SemRush: competitor.ru" })).toBeInTheDocument();
    expect(await screen.findByText(/^4\s?500$/)).toBeInTheDocument();
    expect(screen.getByText(/^120\s?000$/)).toBeInTheDocument();
    expect(screen.getByText("Позиции 1–3")).toBeInTheDocument();
    expect(screen.getByText("120")).toBeInTheDocument();
    expect(screen.getByText("Брендовый трафик")).toBeInTheDocument();
    expect(screen.getByText(/^15\s?000$/)).toBeInTheDocument();
    expect(screen.getByText("История обзора домена")).toBeInTheDocument();
    expect(await screen.findByText("Авторитет")).toBeInTheDocument();
    expect(screen.getByText(/^1\s?200$/)).toBeInTheDocument();
    expect(screen.getByText("Follow")).toBeInTheDocument();
    expect(screen.getByText("900")).toBeInTheDocument();
    expect(screen.getByText("Потерянные ссылки")).toBeInTheDocument();
    expect(screen.getAllByText(/SemRush от/).length).toBeGreaterThan(0);
  });

  it("обновляет обзор и бэклинки с refresh=true", async () => {
    const calls = stubSemrushApi();
    const user = userEvent.setup();
    renderWithProviders(<CompetitorSemrushPanel projectId={1} domain="competitor.ru" />);

    await screen.findByText(/^4\s?500$/);
    await user.click(
      screen.getByRole("button", { name: "Обновить SemRush для competitor.ru" }),
    );

    await waitFor(() => {
      expect(calls.some((url) => url.includes("/overview") && url.includes("refresh=true"))).toBe(true);
      expect(calls.some((url) => url.includes("/backlinks") && url.includes("refresh=true"))).toBe(true);
    });
  });

  it("показывает ошибку модуля и пустые состояния", async () => {
    stubSemrushApi({ status: 422 });
    const { unmount } = renderWithProviders(
      <CompetitorSemrushPanel projectId={1} domain="competitor.ru" />,
    );

    expect(
      await screen.findAllByText("Модуль SemRush не включён или не настроен"),
    ).not.toHaveLength(0);
    unmount();
    vi.unstubAllGlobals();

    stubSemrushApi({
      overview: { ...overview, latest: null, history: [] },
      backlinks: {
        ...backlinks,
        score: null,
        backlinks_count: null,
        domains_count: null,
        follows: null,
        nofollows: null,
        new_backlinks: null,
        lost_backlinks: null,
      },
    });
    renderWithProviders(<CompetitorSemrushPanel projectId={1} domain="competitor.ru" />);

    expect(await screen.findByText("Нет данных SemRush по домену")).toBeInTheDocument();
    expect(await screen.findByText("Бэклинков нет")).toBeInTheDocument();
  });
});
