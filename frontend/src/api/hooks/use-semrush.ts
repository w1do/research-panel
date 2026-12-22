import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type {
  DomainBacklinks,
  DomainOverview,
  DomainPages,
  KeywordGap,
  KeywordMetrics,
  KeywordMetricsRequest,
  PositionChanges,
  SemrushChangeType,
  SemrushChangesKind,
  SemrushGapKind,
  SerpFeatures,
  UrlKeywords,
} from "@/api/types";

import { api } from "../client";
import { queryKeys } from "../query-keys";

type QueryValue = string | number | boolean | null | undefined;

function buildPath(path: string, params: Record<string, QueryValue>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === null || value === undefined || value === "") continue;
    search.set(key, String(value));
  }
  const query = search.toString();
  return query ? `${path}?${query}` : path;
}

function withRefresh(path: string): string {
  return `${path}${path.includes("?") ? "&" : "?"}refresh=true`;
}

function useSemrushGet<T>(queryKey: readonly unknown[], path: string, enabled = true) {
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey,
    queryFn: ({ signal }) => api.get<T>(path, signal),
    enabled: enabled && path.length > 0,
  });
  const refreshMutation = useMutation({
    mutationFn: () => api.get<T>(withRefresh(path)),
    onSuccess: (data) => {
      queryClient.setQueryData(queryKey, data);
    },
  });
  return {
    ...query,
    refresh: () => refreshMutation.mutate(),
    isRefreshing: refreshMutation.isPending,
  };
}

export function useKeywordMetrics(projectId: number) {
  return useMutation({
    mutationFn: (payload: KeywordMetricsRequest) =>
      api.post<KeywordMetrics>(`/projects/${projectId}/semrush/keyword-metrics`, payload),
  });
}

export function useDomainOverview(projectId: number | null, domain: string, months = 12) {
  const path =
    projectId === null
      ? ""
      : buildPath(`/projects/${projectId}/semrush/domains/${encodeURIComponent(domain)}/overview`, {
          months,
        });
  return useSemrushGet<DomainOverview>(
    queryKeys.semrushDomainOverview(projectId ?? 0, domain, months),
    path,
    projectId !== null && domain.trim().length > 0,
  );
}

export function useDomainBacklinks(projectId: number | null, domain: string) {
  const path =
    projectId === null
      ? ""
      : buildPath(
          `/projects/${projectId}/semrush/domains/${encodeURIComponent(domain)}/backlinks`,
          {},
        );
  return useSemrushGet<DomainBacklinks>(
    queryKeys.semrushDomainBacklinks(projectId ?? 0, domain),
    path,
    projectId !== null && domain.trim().length > 0,
  );
}

export function useSerpFeatures(
  projectId: number | null,
  keyword: string | null,
  options: { limit?: number; month?: string | null; enabled?: boolean } = {},
) {
  const limit = options.limit ?? 10;
  const month = options.month ?? null;
  const path =
    projectId === null
      ? ""
      : buildPath(`/projects/${projectId}/semrush/serp`, {
          keyword,
          limit,
          month,
        });
  return useSemrushGet<SerpFeatures>(
    queryKeys.semrushSerp(projectId ?? 0, keyword, limit, month),
    path,
    projectId !== null && (options.enabled ?? true),
  );
}

export interface KeywordGapParams {
  competitor: string;
  gapType?: SemrushGapKind;
  limit?: number;
  offset?: number;
  month?: string | null;
  dryRun?: boolean;
}

export function useKeywordGap(
  projectId: number | null,
  params: KeywordGapParams,
  enabled = true,
) {
  const limit = params.limit ?? 50;
  const offset = params.offset ?? 0;
  const gapType = params.gapType ?? "missing";
  const path =
    projectId === null
      ? ""
      : buildPath(`/projects/${projectId}/semrush/gap`, {
          competitor: params.competitor,
          gap_type: gapType,
          limit,
          offset,
          month: params.month,
          dry_run: params.dryRun,
        });
  return useSemrushGet<KeywordGap>(
    queryKeys.semrushGap(projectId ?? 0, {
      competitor: params.competitor,
      gapType,
      limit,
      offset,
      month: params.month ?? null,
      dryRun: Boolean(params.dryRun),
    }),
    path,
    enabled && projectId !== null && params.competitor.trim().length > 0,
  );
}

export interface DomainPagesParams {
  limit?: number;
  offset?: number;
  month?: string | null;
}

export function useDomainPages(
  projectId: number | null,
  domain: string,
  params: DomainPagesParams = {},
  enabled = true,
) {
  const limit = params.limit ?? 100;
  const offset = params.offset ?? 0;
  const path =
    projectId === null
      ? ""
      : buildPath(
          `/projects/${projectId}/semrush/domains/${encodeURIComponent(domain)}/pages`,
          {
            limit,
            offset,
            month: params.month,
          },
        );
  return useSemrushGet<DomainPages>(
    queryKeys.semrushDomainPages(projectId ?? 0, domain, {
      limit,
      offset,
      month: params.month ?? null,
    }),
    path,
    enabled && projectId !== null && domain.trim().length > 0,
  );
}

export interface UrlKeywordsParams {
  limit?: number;
  offset?: number;
  month?: string | null;
}

export function useUrlKeywords(
  projectId: number | null,
  url: string,
  params: UrlKeywordsParams = {},
  enabled = true,
) {
  const limit = params.limit ?? 100;
  const offset = params.offset ?? 0;
  const path =
    projectId === null
      ? ""
      : buildPath(`/projects/${projectId}/semrush/url-keywords`, {
          url,
          limit,
          offset,
          month: params.month,
        });
  return useSemrushGet<UrlKeywords>(
    queryKeys.semrushUrlKeywords(projectId ?? 0, url, {
      limit,
      offset,
      month: params.month ?? null,
    }),
    path,
    enabled && projectId !== null && url.trim().length > 0,
  );
}

export interface PositionChangesParams {
  kind?: SemrushChangesKind;
  change?: SemrushChangeType | null;
  domain?: string | null;
  limit?: number;
  offset?: number;
  month?: string | null;
}

export function usePositionChanges(
  projectId: number | null,
  params: PositionChangesParams = {},
  enabled = true,
) {
  const kind = params.kind ?? "keywords";
  const limit = params.limit ?? 100;
  const offset = params.offset ?? 0;
  const change = params.change ?? null;
  const domain = params.domain ?? null;
  const path =
    projectId === null
      ? ""
      : buildPath(`/projects/${projectId}/semrush/changes`, {
          kind,
          change,
          domain,
          limit,
          offset,
          month: params.month,
        });
  return useSemrushGet<PositionChanges>(
    queryKeys.semrushChanges(projectId ?? 0, {
      kind,
      change,
      domain,
      limit,
      offset,
      month: params.month ?? null,
    }),
    path,
    enabled && projectId !== null,
  );
}
