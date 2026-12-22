import type { RunKind, SeriesParams, ServiceName } from "./types";

function seriesKey(projectId: number, params: SeriesParams) {
  return [
    "projects",
    projectId,
    "monitoring",
    "series",
    params.days,
    params.queryId ?? null,
    params.limitDomains ?? 10,
    params.kind ?? "all",
  ] as const;
}

export const queryKeys = {
  me: ["auth", "me"] as const,
  regions: ["meta", "regions"] as const,
  projects: ["projects"] as const,
  project: (id: number) => ["projects", id] as const,
  competitors: (projectId: number) => ["projects", projectId, "competitors"] as const,
  latestDiscovery: (projectId: number) =>
    ["projects", projectId, "competitors", "discovery", "latest"] as const,
  discovery: (projectId: number, discoveryId: number) =>
    ["projects", projectId, "competitors", "discovery", discoveryId] as const,
  runs: (projectId: number, kind?: RunKind) =>
    ["projects", projectId, "runs", kind ?? "all"] as const,
  run: (runId: number) => ["runs", runId] as const,
  runAnalysis: (runId: number) => ["runs", runId, "analysis"] as const,
  briefs: (runId: number) => ["runs", runId, "briefs"] as const,
  brief: (briefId: number) => ["briefs", briefId] as const,
  monitoringOverview: (projectId: number) =>
    ["projects", projectId, "monitoring", "overview"] as const,
  monitoringSeries: seriesKey,
  monitoringDiff: (projectId: number, runId: number) =>
    ["projects", projectId, "monitoring", "diff", runId] as const,
  services: ["settings", "services"] as const,
  service: (service: ServiceName) => ["settings", "services", service] as const,
  llmModels: ["settings", "services", "llm", "models"] as const,
  appSettings: ["settings", "app"] as const,
  modules: ["modules"] as const,
  module: (id: string) => ["modules", id] as const,
  semrushKeywordMetrics: (projectId: number, params: Record<string, unknown>) =>
    ["projects", projectId, "semrush", "keyword-metrics", params] as const,
  semrushDomainOverview: (projectId: number, domain: string, months: number) =>
    ["projects", projectId, "semrush", "domain-overview", domain, months] as const,
  semrushDomainBacklinks: (projectId: number, domain: string) =>
    ["projects", projectId, "semrush", "domain-backlinks", domain] as const,
  semrushSerp: (projectId: number, keyword: string | null, limit: number, month: string | null) =>
    ["projects", projectId, "semrush", "serp", keyword ?? "", limit, month ?? ""] as const,
  semrushGap: (projectId: number, params: Record<string, unknown>) =>
    ["projects", projectId, "semrush", "gap", params] as const,
  semrushDomainPages: (projectId: number, domain: string, params: Record<string, unknown>) =>
    ["projects", projectId, "semrush", "domain-pages", domain, params] as const,
  semrushUrlKeywords: (projectId: number, url: string, params: Record<string, unknown>) =>
    ["projects", projectId, "semrush", "url-keywords", url, params] as const,
  semrushChanges: (projectId: number, params: Record<string, unknown>) =>
    ["projects", projectId, "semrush", "changes", params] as const,
};
