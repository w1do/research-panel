import type { FieldValues, Path, UseFormSetError } from "react-hook-form";

import { getValidationIssues } from "./errors";

/**
 * Раскладывает details.validation_failed по полям react-hook-form.
 * FastAPI присылает field вида "body.site_url"; префикс body отбрасывается.
 * Возвращает true, если хотя бы одна ошибка была применена.
 */
export function applyApiFieldErrors<T extends FieldValues>(
  error: unknown,
  setError: UseFormSetError<T>,
  fieldMap: Partial<Record<string, Path<T>>> = {},
): boolean {
  const issues = getValidationIssues(error);
  let applied = false;

  for (const issue of issues) {
    const field = issue.field.replace(/^body\./, "");
    const root = field.split(".")[0] ?? field;
    const mapped = fieldMap[field] ?? fieldMap[root] ?? (field as Path<T>);
    setError(mapped, { type: "server", message: issue.message });
    applied = true;
  }

  return applied;
}
