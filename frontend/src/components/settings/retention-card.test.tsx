import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { AppSettings, AppSettingsUpdate } from "@/api/types";
import { renderWithProviders } from "@/test/test-utils";

import { RetentionCard } from "./retention-card";

const appSettings: AppSettings = {
  retention_days: 90,
  has_pages_proxy: true,
  pages_proxy_url_masked: "http://****:8080",
  competitor_exclude_domains: ["vk.com"],
  competitor_autoadd_threshold: 0.5,
  competitor_serp_keywords: 20,
  competitor_min_sources: 2,
  competitor_portal_pagesinindex: 100000,
  competitor_portal_vis: 50000,
  timezone: "Europe/Moscow",
  monitoring_schedule: "00:00",
  updated_at: "2026-12-01T09:00:00Z",
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function mergeAppSettings(body: AppSettingsUpdate): AppSettings {
  const next = { ...appSettings };
  if (typeof body.retention_days === "number") next.retention_days = body.retention_days;
  if ("pages_proxy_url" in body) {
    next.has_pages_proxy = body.pages_proxy_url !== null && body.pages_proxy_url !== "";
    next.pages_proxy_url_masked = next.has_pages_proxy ? "http://****:8080" : null;
  }
  next.updated_at = "2026-12-02T10:00:00Z";
  return next;
}

function stubAppApi() {
  const calls: { method: string; url: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";
      const body = init?.body ? (JSON.parse(String(init.body)) as AppSettingsUpdate) : undefined;
      calls.push({ method, url, body });
      if (url.endsWith("/settings/app") && method === "PATCH") {
        return jsonResponse(mergeAppSettings(body ?? {}));
      }
      if (url.endsWith("/settings/app")) return jsonResponse(appSettings);
      return jsonResponse({ error: { code: "not_found", message: "Not found", details: null } }, 404);
    }),
  );
  return calls;
}

describe("RetentionCard (app settings)", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("показывает маскированный прокси и read-only расписание", async () => {
    stubAppApi();
    renderWithProviders(<RetentionCard />);

    expect(await screen.findByText("http://****:8080")).toBeInTheDocument();
    expect(screen.getByText("Ежедневно в 00:00 · Europe/Moscow")).toBeInTheDocument();
    expect(screen.getByDisplayValue("90")).toBeInTheDocument();
  });

  it("удаляет прокси страниц через pages_proxy_url: null", async () => {
    const calls = stubAppApi();
    const user = userEvent.setup();
    renderWithProviders(<RetentionCard />);

    expect(await screen.findByText("http://****:8080")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Удалить" }));

    await waitFor(() => {
      expect(calls.filter((call) => call.method === "PATCH").map((call) => call.body)).toContainEqual({
        pages_proxy_url: null,
      });
    });
  });

  it("сохраняет новый прокси страниц", async () => {
    const calls = stubAppApi();
    const user = userEvent.setup();
    renderWithProviders(<RetentionCard />);

    expect(await screen.findByText("http://****:8080")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Новый прокси страниц"), "socks5://proxy:1080");
    await user.click(screen.getByRole("button", { name: "Задать" }));

    await waitFor(() => {
      expect(calls.filter((call) => call.method === "PATCH").map((call) => call.body)).toContainEqual({
        pages_proxy_url: "socks5://proxy:1080",
      });
    });
  });

  it("сохраняет retention_days", async () => {
    const calls = stubAppApi();
    const user = userEvent.setup();
    renderWithProviders(<RetentionCard />);

    const input = await screen.findByLabelText("Дней хранения");
    await user.clear(input);
    await user.type(input, "120");
    await user.click(screen.getByRole("button", { name: "Сохранить" }));

    await waitFor(() => {
      expect(calls.filter((call) => call.method === "PATCH").map((call) => call.body)).toContainEqual({
        retention_days: 120,
      });
    });
  });
});
