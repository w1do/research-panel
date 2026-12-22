import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { UrlKeywords } from "@/api/types";
import { renderWithProviders } from "@/test/test-utils";

import { AnalysisQuickWins, UrlKeywordsPanel } from "./semrush-insights";

const urlKeywords: UrlKeywords = {
  url: "https://own.ru/uslugi/okna",
  month: "2026-12",
  limit: 100,
  offset: 0,
  items: [
    {
      keyword: "пластиковые окна",
      position: 3,
      position_previous: 5,
      volume: 12000,
      keyword_difficulty: 47,
      intents: ["commercial"],
      traffic: 450,
      url: "https://own.ru/uslugi/okna",
    },
    {
      keyword: "монтаж окон",
      position: 9,
      position_previous: null,
      volume: 3200,
      keyword_difficulty: 28,
      intents: ["transactional"],
      traffic: 120,
      url: "https://own.ru/uslugi/okna",
    },
  ],
  fetched_at: "2026-12-20T10:00:00Z",
  source: "semrush",
  warnings: [],
  total: 2,
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function stubUrlKeywords(options: { status?: number } = {}) {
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
      return jsonResponse(urlKeywords);
    }),
  );
  return calls;
}

describe("UrlKeywordsPanel", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("запрашивает ключи URL и показывает позиции, Kd и трафик", async () => {
    const calls = stubUrlKeywords();
    const user = userEvent.setup();
    renderWithProviders(<UrlKeywordsPanel projectId={1} />);

    await user.type(screen.getByLabelText("URL страницы"), "https://own.ru/uslugi/okna");
    await user.click(screen.getByRole("button", { name: "Показать ключи" }));

    expect(await screen.findByText("пластиковые окна")).toBeInTheDocument();
    expect(screen.getByText("монтаж окон")).toBeInTheDocument();
    expect(screen.getByText("47")).toBeInTheDocument();
    expect(screen.getAllByText("Коммерческий").length).toBeGreaterThan(0);
    expect(screen.getByText("450")).toBeInTheDocument();
    expect(screen.getByText(/SemRush от/)).toBeInTheDocument();
    expect(calls.some((url) => url.includes("/semrush/url-keywords") && url.includes("url="))).toBe(true);

    await user.click(screen.getByRole("button", { name: "Обновить ключи URL" }));
    await waitFor(() => {
      expect(calls.some((url) => url.includes("refresh=true"))).toBe(true);
    });
  });

  it("проверяет формат URL до запроса", async () => {
    const calls = stubUrlKeywords();
    const user = userEvent.setup();
    renderWithProviders(<UrlKeywordsPanel projectId={1} />);

    await user.type(screen.getByLabelText("URL страницы"), "own.ru/okna");
    await user.click(screen.getByRole("button", { name: "Показать ключи" }));

    expect(await screen.findByText("Нужен абсолютный URL http(s)")).toBeInTheDocument();
    expect(calls).toHaveLength(0);
  });

  it("показывает ошибку недоступного модуля", async () => {
    stubUrlKeywords({ status: 422 });
    const user = userEvent.setup();
    renderWithProviders(<UrlKeywordsPanel projectId={1} />);

    await user.type(screen.getByLabelText("URL страницы"), "https://own.ru/okna");
    await user.click(screen.getByRole("button", { name: "Показать ключи" }));

    expect(
      await screen.findByText("Модуль SemRush не включён или не настроен"),
    ).toBeInTheDocument();
  });
});

describe("AnalysisQuickWins", () => {
  it("показывает пустое состояние", () => {
    renderWithProviders(<AnalysisQuickWins items={[]} />);
    expect(screen.getByText("Быстрых побед нет")).toBeInTheDocument();
  });
});
