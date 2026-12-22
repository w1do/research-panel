export const ROUTES = {
  login: "/login",
  workspace: "/",
  competitors: "/competitors",
  research: "/research",
  monitoring: "/monitoring",
  modules: "/modules",
  settings: "/settings",
} as const;

export type AppPath = (typeof ROUTES)[keyof typeof ROUTES];

interface RouteSearch {
  project?: number | null;
  run?: number | null;
  tab?: string | null;
}

/**
 * Собирает типизированный путь с проектным контекстом (?project=&run=).
 */
export function routeTo(path: AppPath, search: RouteSearch = {}): string {
  const params = new URLSearchParams();
  if (typeof search.project === "number") params.set("project", String(search.project));
  if (typeof search.run === "number") params.set("run", String(search.run));
  if (search.tab) params.set("tab", search.tab);
  const query = params.toString();
  return query ? `${path}?${query}` : path;
}
