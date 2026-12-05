import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { AppSettings, AppSettingsUpdate } from "@/api/types";
import { renderWithProviders } from "@/test/test-utils";

import { CompetitorDiscoverySettings } from "./competitor-discovery-settings";

const appSettings: AppSettings = {
  retention_days: 90,
  has_pages_proxy: false,
  pages_proxy_url_masked: null,
  competitor_exclude_domains: ["vk.com"],
  competitor_autoadd_threshold: 0.42,
  competitor_serp_keywords: 20,
  competitor_min_sources: 2,
  competitor_portal_pagesinindex: 100000,
  competitor_portal_vis: 50000,
  timezone: "Europe/Moscow",
  monitoring_schedule: "00:00",
  updated_at: "2026-12-05T09:00:00Z",
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function stubSettings() {
  const calls: { method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";
      const body = init?.body ? (JSON.parse(String(init.body)) as AppSettingsUpdate) : undefined;
      calls.push({ method, body });
      if (url.endsWith("/settings/app") && method === "PATCH") {
        return jsonResponse({ ...appSettings, ...body });
      }
      if (url.endsWith("/settings/app")) return jsonResponse(appSettings);
      return jsonResponse({ error: { code: "not_found", message: "Нет", details: null } }, 404);
    }),
  );
  return calls;
}

describe("CompetitorDiscoverySettings", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("отправляет только изменённый порог", async () => {
    const calls = stubSettings();
    const user = userEvent.setup();
    renderWithProviders(<CompetitorDiscoverySettings />);

    const threshold = await screen.findByLabelText("Порог авто-добавления");
    await waitFor(() => expect(threshold).toHaveValue(0.42));
    fireEvent.change(threshold, { target: { value: "0.7" } });
    await user.click(screen.getByRole("button", { name: "Сохранить" }));

    await waitFor(() => {
      expect(calls.filter((call) => call.method === "PATCH").map((call) => call.body)).toContainEqual({
        competitor_autoadd_threshold: 0.7,
      });
    });
  });

  it("валидирует домены и не отправляет запрос", async () => {
    const calls = stubSettings();
    const user = userEvent.setup();
    renderWithProviders(<CompetitorDiscoverySettings />);

    const domains = await screen.findByLabelText("Исключаемые домены");
    await waitFor(() => expect(domains).toHaveValue("vk.com"));
    await user.clear(domains);
    await user.type(domains, "https://bad");
    await user.click(screen.getByRole("button", { name: "Сохранить" }));

    expect(await screen.findByText(/Проверьте домены/)).toBeInTheDocument();
    expect(calls.some((call) => call.method === "PATCH")).toBe(false);
  });

  it("сохраняет список исключений", async () => {
    const calls = stubSettings();
    const user = userEvent.setup();
    renderWithProviders(<CompetitorDiscoverySettings />);

    const domains = await screen.findByLabelText("Исключаемые домены");
    await waitFor(() => expect(domains).toHaveValue("vk.com"));
    await user.clear(domains);
    await user.type(domains, "vk.com\nyoutube.com");
    await user.click(screen.getByRole("button", { name: "Сохранить" }));

    await waitFor(() => {
      expect(calls.filter((call) => call.method === "PATCH").map((call) => call.body)).toContainEqual({
        competitor_exclude_domains: ["vk.com", "youtube.com"],
      });
    });
  });
});
