import { screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "@/test/test-utils";

import { SettingsPage } from "./settings";

function stubSettingsApi() {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = typeof input === "string" ? input : input.toString();
      const body = url.includes("/settings/app")
        ? {
            retention_days: 30,
            has_pages_proxy: false,
            pages_proxy_url_masked: null,
            competitor_exclude_domains: [],
            competitor_autoadd_threshold: 0.5,
            competitor_serp_keywords: 20,
            competitor_min_sources: 2,
            competitor_portal_pagesinindex: 100000,
            competitor_portal_vis: 50000,
            timezone: "Europe/Moscow",
            monitoring_schedule: "00:00",
            updated_at: "2026-12-01T09:00:00Z",
          }
        : url.includes("/spend")
          ? { period: "2026-12", warn_percent: 80, providers: [] }
          : null;
      return new Response(JSON.stringify(body), {
        status: body === null ? 404 : 200,
        headers: { "content-type": "application/json" },
      });
    }),
  );
}

describe("SettingsPage", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("показывает прикладные настройки и ссылку на модули без вкладок сервисов", async () => {
    stubSettingsApi();
    renderWithProviders(<SettingsPage />);

    expect(
      await screen.findByText(/Прикладные настройки панели/),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Модули провайдеров" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Перейти к модулям/ })).toHaveAttribute(
      "href",
      "/modules",
    );
    expect(screen.queryByRole("tab", { name: "SerpAPI" })).not.toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "Keys.so" })).not.toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "SemRush" })).not.toBeInTheDocument();
    expect(screen.queryByRole("tab", { name: "LLM" })).not.toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Приложение" })).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Автоподбор конкурентов" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Расходы провайдеров" })).toBeInTheDocument();
  });
});
