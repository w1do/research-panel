import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  clearToken,
  getToken,
  setToken,
  UNAUTHORIZED_EVENT,
} from "@/lib/auth-storage";
import { RUN_IN_PROGRESS_EVENT, type RunInProgressDetail } from "@/lib/api-events";

import { api, ApiError } from "./client";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function errorEnvelope(code: string, message: string, details: unknown = null) {
  return { error: { code, message, details } };
}

describe("api client", () => {
  beforeEach(() => {
    clearToken();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("добавляет Bearer-токен к запросу", async () => {
    setToken("secret-token");
    const fetchMock = vi.fn(async (_input: string, _init?: RequestInit) => jsonResponse([]));
    vi.stubGlobal("fetch", fetchMock);

    await api.get("/projects");

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [, init] = fetchMock.mock.calls[0];
    const headers = init?.headers as Headers;
    expect(headers.get("Authorization")).toBe("Bearer secret-token");
  });

  it("разбирает конверт ошибки и сообщение", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse(
          errorEnvelope("not_found", "Прогон не найден", { run_id: 7 }),
          404,
        ),
      ),
    );

    const promise = api.get("/runs/7");
    await expect(promise).rejects.toBeInstanceOf(ApiError);

    const error = (await promise.catch((value: unknown) => value)) as ApiError;
    expect(error.status).toBe(404);
    expect(error.code).toBe("not_found");
    expect(error.message).toBe("Прогон не найден");
    expect(error.details).toEqual({ run_id: 7 });
  });

  it("при 401 очищает токен и уведомляет приложение", async () => {
    setToken("expired-token");
    const listener = vi.fn();
    window.addEventListener(UNAUTHORIZED_EVENT, listener);
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse(errorEnvelope("unauthorized", "Требуется авторизация"), 401)),
    );

    await expect(api.get("/projects")).rejects.toMatchObject({
      status: 401,
      code: "unauthorized",
      message: "Требуется авторизация",
    });
    expect(getToken()).toBeNull();
    expect(listener).toHaveBeenCalledTimes(1);

    window.removeEventListener(UNAUTHORIZED_EVENT, listener);
  });

  it("разбирает validation_failed details [{field, message}] (422)", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse(
          errorEnvelope("validation_failed", "Некорректные данные запроса", [
            { field: "body.name", message: "Field required" },
            { field: "body.queries", message: "At least one query" },
          ]),
          422,
        ),
      ),
    );

    try {
      await api.post("/projects", {});
      expect.unreachable("Запрос должен был завершиться ошибкой");
    } catch (error) {
      expect(error).toBeInstanceOf(ApiError);
      const apiError = error as ApiError;
      expect(apiError.status).toBe(422);
      expect(apiError.code).toBe("validation_failed");
      expect(apiError.message).toBe("Некорректные данные запроса");
      expect(apiError.details).toEqual([
        { field: "body.name", message: "Field required" },
        { field: "body.queries", message: "At least one query" },
      ]);
    }
  });

  it("на 409 run_in_progress публикует run_id для перехода к прогону", async () => {
    const listener = vi.fn();
    window.addEventListener(RUN_IN_PROGRESS_EVENT, listener);
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse(
          errorEnvelope("run_in_progress", "По этому запросу уже выполняется прогон", {
            run_id: 42,
          }),
          409,
        ),
      ),
    );

    await expect(api.post("/projects/1/research", {})).rejects.toMatchObject({
      status: 409,
      code: "run_in_progress",
    });

    expect(listener).toHaveBeenCalledTimes(1);
    const event = listener.mock.calls[0]?.[0] as CustomEvent<RunInProgressDetail>;
    expect(event.detail.runId).toBe(42);

    window.removeEventListener(RUN_IN_PROGRESS_EVENT, listener);
  });

  it("не разлогинивает при неверных данных входа (401 на /auth/login)", async () => {
    setToken("existing-token");
    const listener = vi.fn();
    window.addEventListener(UNAUTHORIZED_EVENT, listener);
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse(errorEnvelope("unauthorized", "Неверный email или пароль"), 401)),
    );

    await expect(api.post("/auth/login", { email: "a@b.c", password: "x" })).rejects.toMatchObject({
      status: 401,
      code: "unauthorized",
    });
    expect(getToken()).toBe("existing-token");
    expect(listener).not.toHaveBeenCalled();

    window.removeEventListener(UNAUTHORIZED_EVENT, listener);
  });
});
