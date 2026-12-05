import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { ServiceSetting } from "@/api/types";
import { renderWithProviders } from "@/test/test-utils";

import { SettingsPage } from "./settings";

const services: ServiceSetting[] = [
  {
    service: "serpapi",
    title: "SerpAPI",
    enabled: true,
    configured: true,
    has_key: true,
    api_key_masked: "serp-****-1234",
    base_url: "https://serpapi.com",
    default_base_url: "https://serpapi.com",
    model: null,
    default_model: null,
    has_proxy: false,
    proxy_url_masked: null,
    warning: null,
    last_check: null,
    updated_at: "2026-12-01T09:00:00Z",
  },
  {
    service: "keysso",
    title: "Keys.so",
    enabled: true,
    configured: true,
    has_key: true,
    api_key_masked: "keys-****-5678",
    base_url: "https://api.keys.so",
    default_base_url: "https://api.keys.so",
    model: null,
    default_model: null,
    has_proxy: true,
    proxy_url_masked: "http://****:8080",
    warning: null,
    last_check: null,
    updated_at: "2026-12-01T09:00:00Z",
  },
  {
    service: "semrush",
    title: "SemRush",
    enabled: false,
    configured: false,
    has_key: false,
    api_key_masked: null,
    base_url: "https://api.semrush.com",
    default_base_url: "https://api.semrush.com",
    model: null,
    default_model: null,
    has_proxy: false,
    proxy_url_masked: null,
    warning: "Ключ не задан — источник недоступен в поиске",
    last_check: null,
    updated_at: "2026-12-01T09:00:00Z",
  },
  {
    service: "llm",
    title: "LLM (OpenCode Go)",
    enabled: true,
    configured: true,
    has_key: true,
    api_key_masked: "llm-****-9012",
    base_url: "https://opencode.go/v1",
    default_base_url: "https://opencode.go/v1",
    model: "deepseek-v4.1-flash",
    default_model: "deepseek-v4.1-flash",
    has_proxy: false,
    proxy_url_masked: null,
    warning: null,
    last_check: null,
    updated_at: "2026-12-01T09:00:00Z",
  },
];

function stubSettingsApi() {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = typeof input === "string" ? input : input.toString();
      const models = [
        { id: "deepseek-v4.1-flash", name: "DeepSeek V4.1 Flash" },
        { id: "other-model", name: "Other Model" },
      ];
      const body = url.includes("/settings/services/llm/models")
        ? models
        : url.includes("/settings/services")
          ? services
          : url.includes("/settings/app")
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

  it("показывает вкладки сервисов с маскированным ключом", async () => {
    stubSettingsApi();
    renderWithProviders(<SettingsPage />);

    expect(await screen.findByRole("heading", { name: "Сервисы и доступы" })).toBeInTheDocument();
    expect(await screen.findByText("serp-****-1234")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "SerpAPI" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Keys.so" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "SemRush" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "LLM" })).toBeInTheDocument();
    expect(screen.getByText("Настроен")).toBeInTheDocument();
  });

  it("переключается на вкладку другого сервиса и показывает его настройки", async () => {
    stubSettingsApi();
    const user = userEvent.setup();
    renderWithProviders(<SettingsPage />);

    expect(await screen.findByText("serp-****-1234")).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "Keys.so" }));

    expect(await screen.findByText("keys-****-5678")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Keys.so" })).toBeInTheDocument();
    expect(screen.getByLabelText("API-ключ")).toBeInTheDocument();
    expect(screen.getByLabelText("Base URL")).toBeInTheDocument();
  });

  it("показывает читаемое имя модели на вкладке LLM", async () => {
    stubSettingsApi();
    const user = userEvent.setup();
    renderWithProviders(<SettingsPage />);

    expect(await screen.findByText("serp-****-1234")).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "LLM" }));

    const modelSelect = await screen.findByRole("combobox", { name: "Модель" });
    await waitFor(() => expect(modelSelect).toHaveTextContent("DeepSeek V4.1 Flash"));
    expect(screen.getAllByText("DeepSeek V4.1 Flash").length).toBeGreaterThan(0);
  });
});
