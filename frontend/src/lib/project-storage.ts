export const PROJECT_STORAGE_KEY = "research-panel.project";

export function readStoredProjectId(): number | null {
  try {
    const raw = window.localStorage.getItem(PROJECT_STORAGE_KEY);
    if (!raw) return null;
    const parsed = Number(raw);
    return Number.isFinite(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

export function storeProjectId(id: number): void {
  try {
    window.localStorage.setItem(PROJECT_STORAGE_KEY, String(id));
  } catch {
    // localStorage может быть недоступен — контекст проекта продолжит жить в URL.
  }
}
