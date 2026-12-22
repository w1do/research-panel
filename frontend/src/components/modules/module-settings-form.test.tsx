import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Module, ModuleUpdatePayload } from "@/api/types";
import { renderWithProviders } from "@/test/test-utils";

import { ModuleSettingsForm } from "./module-settings-form";

const semrushModule: Module = {
  id: "semrush",
  name: "SemRush",
  description: "Спрос, похожие и вопросные запросы, ключи и конкуренты.",
  capabilities: ["demand", "keywords", "competitors", "related", "questions", "insights"],
  priority: 10,
  enabled: true,
  configured: true,
  state: "ok",
  settings: [
    {
      key: "api_key",
      label: "API-ключ",
      type: "secret",
      value: null,
      masked: "v3-****-1111",
      default: null,
      required: false,
      hint: "Ключ API v3 (устарел с 16.11.2026, отключается в конце 2027 года)",
      options: [],
    },
    {
      key: "api_key_v4",
      label: "API-ключ v4",
      type: "secret",
      value: null,
      masked: "v4-****-2222",
      default: null,
      required: false,
      hint: "Ключ API v4 из раздела API keys личного кабинета SemRush",
      options: [],
    },
    {
      key: "api_version",
      label: "Версия API",
      type: "select",
      value: "auto",
      masked: null,
      default: "auto",
      required: false,
      hint: "auto — v4 при заданном ключе v4, иначе v3; v4; v3 (устарел)",
      options: ["auto", "v4", "v3"],
    },
    {
      key: "base_url",
      label: "Базовый URL",
      type: "url",
      value: "https://api.semrush.com",
      masked: null,
      default: "https://api.semrush.com",
      required: false,
      hint: "Адрес API SemRush без завершающего слэша",
      options: [],
    },
    {
      key: "proxy_url",
      label: "Прокси",
      type: "secret",
      value: null,
      masked: null,
      default: null,
      required: false,
      hint: "Прокси для обхода географической блокировки SemRush",
      options: [],
    },
  ],
  last_check: null,
  cooldown_until: null,
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function mergeModule(module: Module, payload: ModuleUpdatePayload): Module {
  const next: Module = { ...module, settings: module.settings.map((field) => ({ ...field })) };
  const patch = payload.settings;
  if (patch) {
    next.settings = next.settings.map((field) => {
      if (!(field.key in patch)) return field;
      const value = patch[field.key];
      if (field.type === "secret") {
        return { ...field, masked: typeof value === "string" ? "new-****-0000" : null };
      }
      return { ...field, value };
    });
  }
  return next;
}

function stubModuleApi() {
  const calls: { method: string; url: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ method, url, body });
      if (url.endsWith("/modules/semrush") && method === "PATCH") {
        return jsonResponse(mergeModule(semrushModule, (body ?? {}) as ModuleUpdatePayload));
      }
      return jsonResponse({ error: { code: "not_found", message: "Нет", details: null } }, 404);
    }),
  );
  return calls;
}

describe("ModuleSettingsForm", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("очищает секрет v4 через null", async () => {
    const calls = stubModuleApi();
    const user = userEvent.setup();
    renderWithProviders(<ModuleSettingsForm module={semrushModule} />);

    expect(screen.getByLabelText("API-ключ v4")).toHaveAttribute("placeholder", "v4-****-2222");
    await user.click(screen.getByRole("button", { name: "Очистить API-ключ v4" }));

    await waitFor(() => {
      expect(calls.find((call) => call.method === "PATCH")?.body).toEqual({
        settings: { api_key_v4: null },
      });
    });
  });

  it("сохраняет ключ v4 и выбранную версию API", async () => {
    const calls = stubModuleApi();
    const user = userEvent.setup();
    renderWithProviders(<ModuleSettingsForm module={semrushModule} />);

    await user.type(screen.getByLabelText("API-ключ v4"), "v4-secret-value");
    await user.click(screen.getByRole("combobox", { name: "Версия API" }));
    await user.click(await screen.findByRole("option", { name: "v4" }));
    await user.click(screen.getByRole("button", { name: "Сохранить" }));

    await waitFor(() => {
      expect(calls.find((call) => call.method === "PATCH")?.body).toEqual({
        settings: { api_key_v4: "v4-secret-value", api_version: "v4" },
      });
    });
  });
});
