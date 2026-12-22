import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { Module, ModuleUpdatePayload } from "@/api/types";
import { renderWithProviders } from "@/test/test-utils";

import { ModulesPage } from "./modules";

const modulesFixture: Module[] = [
  {
    id: "serpapi",
    name: "SerpAPI",
    description: "Органическая выдача, подсказки поиска, PAA и похожие запросы.",
    capabilities: ["serp", "demand", "related", "questions"],
    priority: 30,
    enabled: true,
    configured: true,
    state: "ok",
    settings: [
      {
        key: "api_key",
        label: "API-ключ",
        type: "secret",
        value: null,
        masked: "serp-****-1234",
        default: null,
        required: true,
        hint: "Ключ из личного кабинета SerpAPI",
        options: [],
      },
      {
        key: "base_url",
        label: "Базовый URL",
        type: "url",
        value: "https://serpapi.com",
        masked: null,
        default: "https://serpapi.com",
        required: false,
        hint: "Адрес API SerpAPI",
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
        hint: null,
        options: [],
      },
    ],
    last_check: null,
    cooldown_until: null,
  },
  {
    id: "keysso",
    name: "Keys.so",
    description: "Частотность, похожие ключи, дашборд ключа и ключи конкурентов.",
    capabilities: ["demand", "keywords", "competitors", "related", "questions"],
    priority: 20,
    enabled: true,
    configured: true,
    state: "ok",
    settings: [
      {
        key: "api_key",
        label: "API-ключ",
        type: "secret",
        value: null,
        masked: "keys-****-5678",
        default: null,
        required: true,
        hint: "Ключ из личного кабинета Keys.so",
        options: [],
      },
      {
        key: "base_url",
        label: "Базовый URL",
        type: "url",
        value: "https://api.keys.so",
        masked: null,
        default: "https://api.keys.so",
        required: false,
        hint: null,
        options: [],
      },
    ],
    last_check: null,
    cooldown_until: null,
  },
  {
    id: "semrush",
    name: "SemRush",
    description: "Спрос, похожие и вопросные запросы, ключи и конкуренты.",
    capabilities: ["demand", "keywords", "competitors", "related", "questions"],
    priority: 10,
    enabled: true,
    configured: false,
    state: "unconfigured",
    settings: [
      {
        key: "api_key",
        label: "API-ключ",
        type: "secret",
        value: null,
        masked: null,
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
        masked: null,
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
        hint: "Адрес API SemRush без завершающего слэша; пути v4 добавляются как /apis/v4/...",
        options: [],
      },
      {
        key: "proxy_url",
        label: "Прокси",
        type: "secret",
        value: null,
        masked: "http://****",
        default: null,
        required: false,
        hint: "Прокси для обхода географической блокировки SemRush",
        options: [],
      },
      {
        key: "mode",
        label: "Режим",
        type: "select",
        value: "fast",
        masked: null,
        default: "fast",
        required: false,
        hint: "Скорость сбора данных",
        options: ["fast", "full"],
      },
    ],
    last_check: null,
    cooldown_until: null,
  },
  {
    id: "llm",
    name: "LLM (OpenCode Go)",
    description: "Генерация рекомендаций и контент-брифов через OpenAI-совместимый API.",
    capabilities: ["llm"],
    priority: 10,
    enabled: false,
    configured: false,
    state: "paused",
    settings: [
      {
        key: "api_key",
        label: "API-ключ",
        type: "secret",
        value: null,
        masked: "llm-****-9012",
        default: null,
        required: true,
        hint: "Ключ OpenCode Go",
        options: [],
      },
      {
        key: "base_url",
        label: "Базовый URL",
        type: "url",
        value: "https://opencode.go/v1",
        masked: null,
        default: "https://opencode.go/v1",
        required: false,
        hint: null,
        options: [],
      },
      {
        key: "model",
        label: "Модель",
        type: "text",
        value: "deepseek-v4.1-flash",
        masked: null,
        default: "deepseek-v4.1-flash",
        required: false,
        hint: null,
        options: [],
      },
    ],
    last_check: null,
    cooldown_until: null,
  },
];

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function mergeModule(module: Module, payload: ModuleUpdatePayload): Module {
  const next: Module = { ...module, settings: module.settings.map((field) => ({ ...field })) };
  if (typeof payload.enabled === "boolean") {
    next.enabled = payload.enabled;
    if (!payload.enabled) next.state = "paused";
    else next.state = next.configured ? "ok" : "unconfigured";
  }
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
    const hasKey = next.settings.some(
      (field) => field.key === "api_key" && field.masked !== null,
    );
    next.configured = hasKey;
    if (next.enabled) next.state = hasKey ? "ok" : "unconfigured";
  }
  return next;
}

interface StubOptions {
  testResult?: { status: "ok" | "warning" | "error"; message: string; latency_ms: number };
}

function stubModulesApi(options: StubOptions = {}) {
  let store = modulesFixture;
  const calls: { method: string; url: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.toString();
      const path = url.split("?")[0] ?? url;
      const method = init?.method ?? "GET";
      const body = init?.body ? (JSON.parse(String(init.body)) as unknown) : undefined;
      calls.push({ method, url, body });

      const testMatch = path.match(/\/modules\/([^/]+)\/test$/);
      if (testMatch && method === "POST") {
        return jsonResponse(
          options.testResult ?? { status: "ok", message: "Ключ принят", latency_ms: 321 },
        );
      }

      const moduleMatch = path.match(/\/modules\/([^/]+)$/);
      if (moduleMatch && method === "PATCH") {
        const id = moduleMatch[1];
        const current = store.find((module) => module.id === id);
        if (!current) return jsonResponse({ error: { code: "not_found", message: "Нет" } }, 404);
        const updated = mergeModule(current, (body ?? {}) as ModuleUpdatePayload);
        store = store.map((module) => (module.id === id ? updated : module));
        return jsonResponse(updated);
      }

      if (path.endsWith("/modules") && method === "GET") {
        return jsonResponse({ items: store });
      }

      return jsonResponse({ error: { code: "not_found", message: "Нет", details: null } }, 404);
    }),
  );
  return { calls };
}

function patchBodies(calls: { method: string; url: string; body: unknown }[]) {
  return calls
    .filter((call) => call.method === "PATCH")
    .map((call) => ({ url: call.url, body: call.body }));
}

describe("ModulesPage", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("показывает список модулей, роли и предупреждение о непокрытой роли", async () => {
    stubModulesApi();
    renderWithProviders(<ModulesPage />);

    expect(await screen.findByRole("heading", { name: "SerpAPI" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Keys.so" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "SemRush" })).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "LLM (OpenCode Go)" }),
    ).toBeInTheDocument();
    expect(
      screen.getAllByText("Органическая выдача, подсказки поиска, PAA и похожие запросы.")
        .length,
    ).toBeGreaterThan(0);
    expect(screen.getAllByText("Выдача").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Ключи").length).toBeGreaterThan(0);
    expect(screen.getByRole("heading", { name: "Активные роли" })).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent(/Не покрыты роли: Рекомендации/);
  });

  it("переключает модуль и отправляет PATCH enabled", async () => {
    const { calls } = stubModulesApi();
    const user = userEvent.setup();
    renderWithProviders(<ModulesPage />);

    const toggle = await screen.findByRole("switch", { name: "Включить модуль SemRush" });
    await user.click(toggle);

    await waitFor(() => {
      expect(patchBodies(calls)).toContainEqual({
        url: "/api/modules/semrush",
        body: { enabled: false },
      });
    });
  });

  it("строит форму настроек по манифесту: secret маскируется, select показывает options", async () => {
    stubModulesApi();
    const user = userEvent.setup();
    renderWithProviders(<ModulesPage />);

    const keyInput = await screen.findByLabelText("API-ключ");
    expect(keyInput).toHaveAttribute("type", "password");
    expect(keyInput).toHaveAttribute("placeholder", "serp-****-1234");
    expect(keyInput).toHaveValue("");
    expect(screen.getByLabelText("Базовый URL")).toHaveValue("https://serpapi.com");
    expect(screen.getByText("Ключ из личного кабинета SerpAPI")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Настроить модуль SemRush" }));
    expect(
      await screen.findByRole("heading", { name: "Настройки модуля SemRush" }),
    ).toBeInTheDocument();

    const select = await screen.findByRole("combobox", { name: "Режим" });
    await user.click(select);
    expect(await screen.findByRole("option", { name: "full" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "fast" })).toBeInTheDocument();
  });

  it("очищает секрет через null", async () => {
    const { calls } = stubModulesApi();
    const user = userEvent.setup();
    renderWithProviders(<ModulesPage />);

    await screen.findByLabelText("API-ключ");
    await user.click(screen.getByRole("button", { name: "Очистить API-ключ" }));

    await waitFor(() => {
      expect(patchBodies(calls)).toContainEqual({
        url: "/api/modules/serpapi",
        body: { settings: { api_key: null } },
      });
    });
  });

  it("показывает результат проверки модуля и время", async () => {
    stubModulesApi({ testResult: { status: "ok", message: "Ключ принят", latency_ms: 321 } });
    const user = userEvent.setup();
    renderWithProviders(<ModulesPage />);

    await user.click(
      await screen.findByRole("button", { name: "Проверить модуль SerpAPI" }),
    );

    const status = await screen.findByRole("status");
    expect(status).toHaveTextContent("Успешно");
    expect(status).toHaveTextContent("Ключ принят");
    expect(status).toHaveTextContent("321 мс");
  });

  it("скрывает форму настроек у выключенного модуля", async () => {
    stubModulesApi();
    const user = userEvent.setup();
    renderWithProviders(<ModulesPage />);

    await screen.findByLabelText("API-ключ");
    await user.click(screen.getByRole("button", { name: "Настроить модуль LLM (OpenCode Go)" }));

    expect(
      await screen.findByText("Модуль выключен — настройки недоступны"),
    ).toBeInTheDocument();
    expect(screen.queryByLabelText("API-ключ")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Сохранить" })).not.toBeInTheDocument();
  });

  it("показывает поля SemRush v4, маску секрета и подсказку про версию API", async () => {
    stubModulesApi();
    const user = userEvent.setup();
    renderWithProviders(<ModulesPage />);

    await user.click(await screen.findByRole("button", { name: "Настроить модуль SemRush" }));

    const keyV4 = await screen.findByLabelText("API-ключ v4");
    expect(keyV4).toHaveAttribute("type", "password");
    expect(keyV4).toHaveAttribute("placeholder", "Не задан");
    expect(
      screen.getByText("Ключ API v4 из раздела API keys личного кабинета SemRush"),
    ).toBeInTheDocument();
    expect(
      screen.getByText("auto — v4 при заданном ключе v4, иначе v3; v4; v3 (устарел)"),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Прокси")).toHaveAttribute("placeholder", "http://****");
    expect(
      screen.getByRole("button", { name: "Очистить Прокси" }),
    ).toBeInTheDocument();

    const version = screen.getByRole("combobox", { name: "Версия API" });
    expect(version).toHaveTextContent("auto — авто");
    await user.click(version);
    expect(await screen.findByRole("option", { name: "v4" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "v3 (устарел)" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "auto — авто" })).toBeInTheDocument();
  });
});
