import { getToken, notifyUnauthorized } from "@/lib/auth-storage";
import { notifyRunInProgress } from "@/lib/api-events";

import type { ApiErrorEnvelope } from "./types";

const BASE_URL = (import.meta.env.VITE_API_URL ?? "/api").replace(/\/$/, "");

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;

  constructor(status: number, code: string, message: string, details: unknown = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function parseErrorEnvelope(payload: unknown, status: number): ApiError {
  if (isRecord(payload) && isRecord(payload.error)) {
    const envelope = payload as unknown as ApiErrorEnvelope;
    const message = typeof envelope.error.message === "string" && envelope.error.message.trim()
      ? envelope.error.message
      : `Ошибка запроса (${status})`;
    return new ApiError(
      status,
      typeof envelope.error.code === "string" ? envelope.error.code : "http_error",
      message,
      envelope.error.details ?? null,
    );
  }

  return new ApiError(status, "http_error", `Ошибка запроса (${status})`);
}

function runIdFromDetails(details: unknown): number | null {
  if (!isRecord(details)) return null;
  const runId = details.run_id;
  const parsed = typeof runId === "number" ? runId : Number(runId);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  signal?: AbortSignal;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, signal } = options;
  const headers = new Headers({ Accept: "application/json" });
  const token = getToken();

  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (body !== undefined) headers.set("Content-Type", "application/json");

  let response: Response;
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(
      0,
      "network_error",
      "Сервер недоступен. Проверьте подключение и повторите попытку.",
    );
  }

  if (!response.ok) {
    const payload: unknown = await response.json().catch(() => null);
    const error = parseErrorEnvelope(payload, response.status);

    if (response.status === 401 && !path.startsWith("/auth/login")) {
      notifyUnauthorized();
    }

    if (response.status === 409 && error.code === "run_in_progress") {
      notifyRunInProgress(runIdFromDetails(error.details));
    }

    throw error;
  }

  if (response.status === 204) return undefined as T;

  const text = await response.text();
  if (!text) return undefined as T;
  return JSON.parse(text) as T;
}

export const api = {
  get<T>(path: string, signal?: AbortSignal): Promise<T> {
    return apiRequest<T>(path, { signal });
  },
  post<T>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
    return apiRequest<T>(path, { method: "POST", body, signal });
  },
  patch<T>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
    return apiRequest<T>(path, { method: "PATCH", body, signal });
  },
  put<T>(path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
    return apiRequest<T>(path, { method: "PUT", body, signal });
  },
  delete(path: string, signal?: AbortSignal): Promise<undefined> {
    return apiRequest<undefined>(path, { method: "DELETE", signal });
  },
};
