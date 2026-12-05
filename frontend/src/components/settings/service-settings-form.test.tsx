import { QueryClient } from "@tanstack/react-query";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { queryKeys } from "@/api/query-keys";
import type {
  LlmModel,
  ServiceCheck,
  ServiceSetting,
  ServiceUpdatePayload,
} from "@/api/types";
import { renderWithProviders } from "@/test/test-utils";

import { ServiceSettingsForm } from "./service-settings-form";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

const baseSetting: ServiceSetting = {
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
  has_proxy: true,
  proxy_url_masked: "http://****:8080",
  warning: null,
  last_check: null,
  updated_at: "2026-12-01T09:00:00Z",
};

const llmSetting: ServiceSetting = {
  ...baseSetting,
  service: "llm",
  title: "LLM (OpenCode Go)",
  api_key_masked: "llm-****-9012",
  base_url: "https://opencode.go/v1",
  default_base_url: "https://opencode.go/v1",
  model: "deepseek-v4.1-flash",
  default_model: "deepseek-v4.1-flash",
  has_proxy: false,
  proxy_url_masked: null,
};

const models: LlmModel[] = [
  { id: "deepseek-v4.1-flash", name: "DeepSeek V4.1 Flash" },
  { id: "other-model", name: "Other Model" },
];

const okCheck: ServiceCheck = {
  service: "serpapi",
  status: "ok",
  code: null,
  message: "Соединение установлено",
  checked_at: "2026-12-02T10:00:00Z",
  latency_ms: 120,
};

function mergeSetting(setting: ServiceSetting, body: ServiceUpdatePayload): ServiceSetting {
  const next: ServiceSetting = { ...setting, updated_at: "2026-12-02T10:00:00Z", last_check: null };
  if (body.clear_api_key) {
    next.has_key = false;
    next.configured = false;
    next.api_key_masked = null;
  } else if (body.api_key) {
    next.has_key = true;
    next.api_key_masked = "new-****-0000";
  }
  if ("base_url" in body) next.base_url = body.base_url ?? setting.default_base_url;
  if ("proxy_url" in body) {
    next.has_proxy = body.proxy_url !== null;
    next.proxy_url_masked = body.proxy_url !== null ? "http://****:8080" : null;
  }
  if ("model" in body) next.model = body.model ?? setting.default_model;
  if (typeof body.enabled === "boolean") next.enabled = body.enabled;
  next.configured = next.has_key && next.enabled;
  return next;
}

interface StubOptions {
  setting?: ServiceSetting;
  modelsResponse?: () => Response;
  testResponse?: () => Response;
}

function stubApi(options: StubOptions = {}) {
  const setting = options.setting ?? baseSetting;
  const calls: { method: string; url: string; body: unknown }[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.toString();
    const method = init?.method ?? "GET";
    const body = init?.body ? (JSON.parse(String(init.body)) as unknown) : undefined;
    calls.push({ method, url, body });

    if (url.includes("/settings/services/llm/models")) {
      return options.modelsResponse ? options.modelsResponse() : jsonResponse(models);
    }
    if (url.endsWith("/test") && method === "POST") {
      return options.testResponse
        ? options.testResponse()
        : jsonResponse({ ...okCheck, service: setting.service });
    }
    if (url.includes("/settings/services/") && method === "PATCH") {
      return jsonResponse(mergeSetting(setting, (body ?? {}) as ServiceUpdatePayload));
    }
    return jsonResponse([]);
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls, fetchMock, setting };
}

function patchBodies(calls: { method: string; body: unknown }[]) {
  return calls.filter((call) => call.method === "PATCH").map((call) => call.body);
}

describe("ServiceSettingsForm", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("отправляет proxy_url при сохранении нового прокси", async () => {
    const { calls } = stubApi();
    const user = userEvent.setup();
    renderWithProviders(<ServiceSettingsForm setting={baseSetting} />);

    await user.type(screen.getByLabelText("Proxy URL"), "http://new-proxy:8080");
    await user.click(screen.getByRole("button", { name: "Сохранить" }));

    await waitFor(() => {
      expect(patchBodies(calls)).toContainEqual({ proxy_url: "http://new-proxy:8080" });
    });
  });

  it("удаляет прокси с proxy_url: null", async () => {
    const { calls } = stubApi();
    const user = userEvent.setup();
    renderWithProviders(<ServiceSettingsForm setting={baseSetting} />);

    await user.click(screen.getByRole("button", { name: "Удалить прокси" }));

    await waitFor(() => {
      expect(patchBodies(calls)).toContainEqual({ proxy_url: null });
    });
  });

  it("удаляет ключ через clear_api_key после подтверждения", async () => {
    const { calls } = stubApi();
    const user = userEvent.setup();
    renderWithProviders(<ServiceSettingsForm setting={baseSetting} />);

    await user.click(screen.getByRole("button", { name: "Удалить ключ" }));
    const dialog = await screen.findByRole("alertdialog");
    await user.click(within(dialog).getByRole("button", { name: "Удалить ключ" }));

    await waitFor(() => {
      expect(patchBodies(calls)).toContainEqual({ clear_api_key: true });
    });
  });

  it("сбрасывает base_url на стандартный через null", async () => {
    const { calls } = stubApi();
    const user = userEvent.setup();
    renderWithProviders(<ServiceSettingsForm setting={baseSetting} />);

    await user.click(screen.getByRole("button", { name: "Сбросить на стандартный" }));

    await waitFor(() => {
      expect(patchBodies(calls)).toContainEqual({ base_url: null });
    });
  });

  it("показывает Select моделей и сохраняет выбранную модель", async () => {
    const { calls } = stubApi({ setting: llmSetting });
    const user = userEvent.setup();
    renderWithProviders(<ServiceSettingsForm setting={llmSetting} />);

    const select = await screen.findByRole("combobox", { name: "Модель" });
    await waitFor(() => expect(select).toHaveTextContent("DeepSeek V4.1 Flash"));
    await user.click(select);
    await user.click(await screen.findByRole("option", { name: /Other Model/ }));
    await user.click(screen.getByRole("button", { name: "Сохранить" }));

    await waitFor(() => {
      expect(patchBodies(calls)).toContainEqual({ model: "other-model" });
    });
  });

  it.each([
    {
      status: 422,
      code: "llm_not_configured",
      message: "LLM не настроен — добавьте ключ OpenCode Go",
    },
    {
      status: 502,
      code: "provider_error",
      message: "Провайдер LLM недоступен",
    },
  ])(
    "переключается на ручной ввод модели при $status $code",
    async ({ status, code, message }) => {
      stubApi({
        setting: llmSetting,
        modelsResponse: () =>
          jsonResponse({ error: { code, message, details: null } }, status),
      });
      renderWithProviders(<ServiceSettingsForm setting={llmSetting} />);

      const input = await screen.findByRole("textbox", { name: "Модель" });
      expect(input).toHaveValue("deepseek-v4.1-flash");
      expect(await screen.findByText(new RegExp(message))).toBeInTheDocument();
    },
  );

  it("переключается на ручной ввод при пустом списке моделей", async () => {
    stubApi({ setting: llmSetting, modelsResponse: () => jsonResponse([]) });
    renderWithProviders(<ServiceSettingsForm setting={llmSetting} />);

    expect(await screen.findByRole("textbox", { name: "Модель" })).toHaveValue(
      "deepseek-v4.1-flash",
    );
    expect(screen.getByText(/Провайдер не вернул модели/)).toBeInTheDocument();
  });

  it("передаёт в тест только изменённые поля", async () => {
    const { calls } = stubApi();
    const user = userEvent.setup();
    renderWithProviders(<ServiceSettingsForm setting={baseSetting} />);

    await user.type(screen.getByLabelText("API-ключ"), "new-api-key");
    const baseUrl = screen.getByLabelText("Base URL");
    await user.clear(baseUrl);
    await user.type(baseUrl, "https://new.example");
    await user.type(screen.getByLabelText("Proxy URL"), "http://proxy-new:8080");
    await user.click(screen.getByRole("button", { name: "Проверить соединение" }));

    await waitFor(() => {
      const testCall = calls.find((call) => call.method === "POST" && call.url.endsWith("/test"));
      expect(testCall?.body).toEqual({
        api_key: "new-api-key",
        base_url: "https://new.example",
        proxy_url: "http://proxy-new:8080",
      });
    });
  });

  it("инвалидирует список и конкретный сервис после проверки", async () => {
    const { calls } = stubApi();
    const user = userEvent.setup();
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false, gcTime: Number.POSITIVE_INFINITY } },
    });
    renderWithProviders(<ServiceSettingsForm setting={baseSetting} />, { queryClient });
    queryClient.setQueryData(queryKeys.services, [baseSetting]);
    queryClient.setQueryData(queryKeys.service("serpapi"), baseSetting);

    await user.click(screen.getByRole("button", { name: "Проверить соединение" }));
    await waitFor(() => {
      expect(calls.some((call) => call.method === "POST" && call.url.endsWith("/test"))).toBe(true);
    });
    await waitFor(() => {
      expect(queryClient.getQueryState(queryKeys.services)?.isInvalidated).toBe(true);
      expect(queryClient.getQueryState(queryKeys.service("serpapi"))?.isInvalidated).toBe(true);
    });
  });

  it("показывает warning сервиса и last_check", () => {
    stubApi();
    const setting: ServiceSetting = {
      ...baseSetting,
      warning: "Ключ не задан — источник недоступен в поиске",
      last_check: {
        service: "serpapi",
        status: "error",
        code: "auth_failed",
        message: "Сервис отклонил ключ",
        checked_at: "2026-12-02T09:30:00Z",
        latency_ms: 340,
      },
    };
    renderWithProviders(<ServiceSettingsForm setting={setting} />);

    expect(screen.getByText("Ключ не задан — источник недоступен в поиске")).toBeInTheDocument();
    expect(screen.getByText("Сервис отклонил ключ")).toBeInTheDocument();
    expect(screen.getByText("auth_failed")).toBeInTheDocument();
    expect(screen.getByText(/Последняя проверка/)).toBeInTheDocument();
    expect(screen.getByText("340 мс")).toBeInTheDocument();
  });
});
