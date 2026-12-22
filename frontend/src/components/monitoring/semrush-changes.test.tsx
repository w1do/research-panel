import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { DomainOverview, PositionChanges } from "@/api/types";
import { renderWithProviders } from "@/test/test-utils";

import { SemrushChangesBlock } from "./semrush-changes";

const changes: PositionChanges = {
  kind: "keywords",
  domain: "own.ru",
  change: null,
  month: "2026-12",
  limit: 100,
  offset: 0,
  items: [
    {
      keyword: "пластиковые окна",
      url: "https://own.ru/okna",
      position: 12,
      position_previous: 18,
      change: "rise",
    },
    {
      keyword: "монтаж окон",
      url: null,
      position: null,
      position_previous: 9,
      change: "lost",
    },
  ],
  summary: { new: 4, lost: 2, rise: 12, fall: 7 },
  fetched_at: "2026-12-20T10:00:00Z",
  source: "semrush",
  warnings: [],
  total: 2,
};

const overview: DomainOverview = {
  domain: "own.ru",
  latest: {
    month: "2026-12",
    rank: 5,
    organic_positions: 800,
    organic_traffic: 25000,
    positions_top3: 40,
    positions_top4_10: 120,
    positions_top11_20: 200,
    new_keywords: 10,
    lost_keywords: 5,
    branded_traffic: 4000,
  },
  history: [
    {
      month: "2026-12",
      rank: 5,
      organic_positions: 800,
      organic_traffic: 25000,
      positions_top3: 40,
      positions_top4_10: 120,
      positions_top11_20: 200,
      new_keywords: 10,
      lost_keywords: 5,
      branded_traffic: 4000,
    },
  ],
  fetched_at: "2026-12-20T10:00:00Z",
  source: "stored",
  warnings: [],
  total: null,
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function stubMonitoringApi(options: { changesStatus?: number } = {}) {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = typeof input === "string" ? input : input.toString();
      calls.push(url);
      if (url.includes("/semrush/changes")) {
        if (options.changesStatus && options.changesStatus >= 400) {
          return jsonResponse(
            {
              error: {
                code: "module_not_available",
                message: "Модуль SemRush не включён или не настроен",
                details: null,
              },
            },
            options.changesStatus,
          );
        }
        return jsonResponse(changes);
      }
      if (url.includes("/semrush/domains/own.ru/overview")) {
        return jsonResponse(overview);
      }
      return jsonResponse({ error: { code: "not_found", message: "Нет", details: null } }, 404);
    }),
  );
  return calls;
}

describe("SemrushChangesBlock", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("показывает изменения, сводку и историю домена", async () => {
    const calls = stubMonitoringApi();
    renderWithProviders(<SemrushChangesBlock projectId={1} domain="own.ru" />);

    expect(await screen.findByText("Изменения позиций SemRush")).toBeInTheDocument();
    expect(await screen.findByText("пластиковые окна")).toBeInTheDocument();
    expect(screen.getByText("Новые: 4")).toBeInTheDocument();
    expect(screen.getByText("Потерянные: 2")).toBeInTheDocument();
    expect(screen.getByText("Выросли: 12")).toBeInTheDocument();
    expect(screen.getByText("Упали: 7")).toBeInTheDocument();
    expect(screen.getByText("Рост")).toBeInTheDocument();
    expect(screen.getByText("Потерян")).toBeInTheDocument();
    expect(screen.getByText("История обзора домена")).toBeInTheDocument();
    expect(calls.some((url) => url.includes("kind=keywords"))).toBe(true);
  });

  it("фильтрует по типу изменения, типу сущности и обновляет", async () => {
    const calls = stubMonitoringApi();
    const user = userEvent.setup();
    renderWithProviders(<SemrushChangesBlock projectId={1} domain="own.ru" />);

    await screen.findByText("пластиковые окна");
    await user.click(screen.getByRole("button", { name: "Выросли" }));
    await waitFor(() => {
      expect(calls.some((url) => url.includes("/semrush/changes") && url.includes("change=rise"))).toBe(true);
    });

    await user.click(screen.getByRole("button", { name: "Страницы" }));
    await waitFor(() => {
      expect(calls.some((url) => url.includes("/semrush/changes") && url.includes("kind=pages"))).toBe(true);
    });

    await user.click(screen.getByRole("button", { name: "Обновить изменения позиций" }));
    await waitFor(() => {
      expect(calls.some((url) => url.includes("/semrush/changes") && url.includes("refresh=true"))).toBe(true);
    });
  });

  it("показывает ошибку недоступного модуля", async () => {
    stubMonitoringApi({ changesStatus: 422 });
    renderWithProviders(<SemrushChangesBlock projectId={1} domain="own.ru" />);

    expect(
      await screen.findByText("Модуль SemRush не включён или не настроен"),
    ).toBeInTheDocument();
  });
});
