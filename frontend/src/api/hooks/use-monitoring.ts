import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type {
  MonitoringDiff,
  MonitoringOverview,
  MonitoringRunRequest,
  MonitoringRunResult,
  MonitoringSeries,
  RunStatus,
  SeriesParams,
} from "@/api/types";
import { ACTIVE_RUN_STATUSES } from "@/lib/constants";

import { api } from "../client";
import { queryKeys } from "../query-keys";

function isActive(status: RunStatus | undefined): boolean {
  return status !== undefined && ACTIVE_RUN_STATUSES.includes(status);
}

export function useMonitoringOverview(projectId: number | null) {
  return useQuery({
    queryKey: queryKeys.monitoringOverview(projectId ?? 0),
    queryFn: ({ signal }) =>
      api.get<MonitoringOverview>(`/projects/${projectId}/monitoring`, signal),
    enabled: projectId !== null,
    refetchInterval: (query) => {
      const overview = query.state.data;
      return overview?.queries.some((item) => isActive(item.last_run?.status)) ? 4000 : false;
    },
  });
}

export function useMonitoringSeries(projectId: number | null, params: SeriesParams) {
  const search = new URLSearchParams();
  search.set("days", String(params.days));
  search.set("limit_domains", String(params.limitDomains ?? 10));
  search.set("kind", params.kind ?? "all");
  if (params.queryId) search.set("query_id", String(params.queryId));

  return useQuery({
    queryKey: queryKeys.monitoringSeries(projectId ?? 0, params),
    queryFn: ({ signal }) =>
      api.get<MonitoringSeries>(`/projects/${projectId}/monitoring/series?${search.toString()}`, signal),
    enabled: projectId !== null,
  });
}

export function useMonitoringDiff(projectId: number | null, runId: number | null) {
  return useQuery({
    queryKey: queryKeys.monitoringDiff(projectId ?? 0, runId ?? 0),
    queryFn: ({ signal }) =>
      api.get<MonitoringDiff>(`/projects/${projectId}/monitoring/diff/${runId}`, signal),
    enabled: projectId !== null && runId !== null,
    retry: false,
  });
}

export function useStartMonitoringRun(projectId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: MonitoringRunRequest) =>
      api.post<MonitoringRunResult>(`/projects/${projectId}/monitoring/run`, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.monitoringOverview(projectId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.runs(projectId, "monitoring") });
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
      void queryClient.invalidateQueries({
        queryKey: ["projects", projectId, "monitoring", "series"],
      });
    },
  });
}
