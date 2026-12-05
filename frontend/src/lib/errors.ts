import { ApiError } from "@/api/client";
import type { ValidationIssue } from "@/api/types";

export function getApiError(error: unknown): ApiError | null {
  return error instanceof ApiError ? error : null;
}

export function getErrorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Неизвестная ошибка";
}

export function isApiErrorCode(error: unknown, code: string): boolean {
  return error instanceof ApiError && error.code === code;
}

export function getValidationIssues(error: unknown): ValidationIssue[] {
  if (!(error instanceof ApiError) || error.code !== "validation_failed") return [];
  if (!Array.isArray(error.details)) return [];

  return error.details.flatMap((item): ValidationIssue[] => {
    if (typeof item !== "object" || item === null) return [];
    const record = item as Record<string, unknown>;
    if (typeof record.field !== "string" || typeof record.message !== "string") return [];
    return [{ field: record.field, message: record.message }];
  });
}

export function getRunInProgressId(error: unknown): number | null {
  if (!(error instanceof ApiError) || error.code !== "run_in_progress") return null;
  if (typeof error.details !== "object" || error.details === null) return null;
  const runId = (error.details as Record<string, unknown>).run_id;
  const parsed = typeof runId === "number" ? runId : Number(runId);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
}

export type ConfigurationErrorCode = "sources_not_configured" | "llm_not_configured";

export function getConfigurationErrorCode(error: unknown): ConfigurationErrorCode | null {
  if (!(error instanceof ApiError)) return null;
  if (error.code === "sources_not_configured" || error.code === "llm_not_configured") {
    return error.code;
  }
  return null;
}

export function getDiscoveryInProgressId(error: unknown): number | null {
  if (!(error instanceof ApiError) || error.code !== "discovery_in_progress") return null;
  if (typeof error.details !== "object" || error.details === null) return null;
  const discoveryId = (error.details as Record<string, unknown>).discovery_id;
  const parsed = typeof discoveryId === "number" ? discoveryId : Number(discoveryId);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
}
