import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { AppSettings, AppSettingsUpdate, SpendSummary } from "@/api/types";
import { renderWithProviders } from "@/test/test-utils";

import { ProviderSpendCard } from "./provider-spend-card";

const appSettings: AppSettings = {
  retention_days: 90,
  has_pages_proxy: false,
  pages_proxy_url_masked: null,
  competitor_exclude_domains: [],
  competitor_autoadd_threshold: 0.5,
  competitor_serp_keywords: 20,
  competitor_min_sources: 2,
  competitor_portal_pagesinindex: 100000,
  competitor_portal_vis: 50000,
  provider_spend_limits: { serpapi: 100, keysso: 50 },
  provider_spend_rates: { serpapi: { search: 1 } },
  provider_spend_warn_percent: 80,
  timezone: "Europe/Moscow",
  monitoring_schedule: "00:00",
  updated_at: null,
};

const spend: SpendSummary = {
  period: "2026-12",
  warn_percent: 80,
  providers: [
    {
      provider: "serpapi",
      requests: 2,
      credits: 90,
      limit: 100,
      percent: 90,
      state: "warning",
      by_project: [],
      by_operation: [],
    },
    {
      provider: "keysso",
      requests: 1,
      credits: 10,
      limit: null,
      percent: null,
      state: "unlimited",
      by_project: [],
      by_operation: [],
    },
  ],
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function stubSpend(options: { spend?: SpendSummary; settings?: AppSettings } = {}) {
  const calls: { method: string; url: string; body: unknown }[] = [];
  const currentSettings = options.settings ?? appSettings;
  const currentSpend = options.spend ?? spend;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ method, url, body });
      if (url.includes("/spend")) return jsonResponse(currentSpend);
      if (url.endsWith("/settings/app") && method === "PATCH") {
        return jsonResponse({ ...currentSettings, ...(body as AppSettingsUpdate) });
      }
      if (url.endsWith("/settings/app")) return jsonResponse(currentSettings);
      return jsonResponse({});
    }),
  );
  return calls;
}

describe("ProviderSpendCard", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("показывает расходы и лимиты", async () => {
    stubSpend();
    renderWithProviders(<ProviderSpendCard />);

    expect(await screen.findByText(/90 \/ 100 кредитов/)).toBeInTheDocument();
    expect(screen.getByText(/10 \/ ∞ кредитов/)).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "Расходы SerpAPI" })).toHaveAttribute(
      "aria-valuenow",
      "90",
    );
    expect(screen.getByText("Порог: 80%")).toBeInTheDocument();
  });

  it("показывает операции v4, их ставки в units и подпись про переопределение", async () => {
    stubSpend({
      settings: {
        ...appSettings,
        provider_spend_rates: {
          semrush: {
            v4_keyword_metrics: 20,
            v4_backlinks_overview: 45,
          },
        },
      },
      spend: {
        period: "2026-12",
        warn_percent: 80,
        providers: [
          {
            provider: "semrush",
            requests: 2,
            credits: 40,
            limit: 1000,
            percent: 4,
            state: "ok",
            by_project: [],
            by_operation: [
              {
                project_id: null,
                operation: "v4_keyword_metrics",
                requests: 2,
                credits: 40,
              },
            ],
          },
        ],
      },
    });
    renderWithProviders(<ProviderSpendCard />);

    expect(await screen.findAllByText("Метрики ключей v4")).toHaveLength(2);
    expect(screen.getByText(/2 запр\. · 40 кред\. · ставка 20/)).toBeInTheDocument();
    expect(screen.getByText("20 units")).toBeInTheDocument();
    expect(screen.getByText("45 units")).toBeInTheDocument();
    expect(screen.getByText(/units SemRush/)).toBeInTheDocument();
    expect(screen.getByText(/переопределяются в provider_spend_rates/)).toBeInTheDocument();
  });

  it("сохраняет лимиты через PATCH", async () => {
    const calls = stubSpend();
    const user = userEvent.setup();
    renderWithProviders(<ProviderSpendCard />);

    const input = await screen.findByLabelText("SerpAPI, кредитов");
    await waitFor(() => expect(input).toHaveValue(100));
    fireEvent.change(input, { target: { value: "120" } });
    await user.click(screen.getByRole("button", { name: "Сохранить лимиты" }));

    await waitFor(() => {
      const patch = calls.find((call) => call.method === "PATCH");
      const body = patch?.body as AppSettingsUpdate;
      expect(body?.provider_spend_warn_percent).toBe(80);
      expect(body?.provider_spend_limits?.serpapi).toBe(120);
    });
  });
});
