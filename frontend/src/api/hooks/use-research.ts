import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type {
  RunAnalysis,
  RunDetail,
  RunKind,
  RunStatus,
  RunSummary,
  StartResearchPayload,
} from "@/api/types";
import { ACTIVE_RUN_STATUSES } from "@/lib/constants";

import { api } from "../client";
import { queryKeys } from "../query-keys";

function isActive(status: RunStatus | undefined): boolean {
  return status !== undefined && ACTIVE_RUN_STATUSES.includes(status);
}

export function useStartResearch(projectId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: StartResearchPayload) =>
      api.post<RunSummary>(`/projects/${projectId}/research`, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
      void queryClient.invalidateQueries({ queryKey: queryKeys.runs(projectId, "research") });
    },
  });
}

export function useRuns(projectId: number | null, kind?: RunKind) {
  return useQuery({
    queryKey: queryKeys.runs(projectId ?? 0, kind),
    queryFn: ({ signal }) =>
      api.get<RunSummary[]>(
        `/projects/${projectId}/runs${kind ? `?kind=${kind}` : ""}`,
        signal,
      ),
    enabled: projectId !== null,
    refetchInterval: (query) => {
      const runs = query.state.data;
      return runs?.some((run) => isActive(run.status)) ? 3000 : false;
    },
  });
}

interface UseRunOptions {
  /** Дополнительный опрос, например пока перегенерируется рекомендация. */
  pollIntervalMs?: number | false;
}

export function useRun(runId: number | null, options: UseRunOptions = {}) {
  const { pollIntervalMs } = options;
  return useQuery({
    queryKey: queryKeys.run(runId ?? 0),
    queryFn: ({ signal }) => api.get<RunDetail>(`/runs/${runId}`, signal),
    enabled: runId !== null,
    refetchInterval: (query) => {
      if (pollIntervalMs) return pollIntervalMs;
      return isActive(query.state.data?.status) ? 2500 : false;
    },
  });
}

export function useRunAnalysis(runId: number | null, enabled = true) {
  return useQuery({
    queryKey: queryKeys.runAnalysis(runId ?? 0),
    queryFn: ({ signal }) => api.get<RunAnalysis>(`/runs/${runId}/analysis`, signal),
    enabled: runId !== null && enabled,
    staleTime: 60_000,
  });
}

export function useRetryRun() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (runId: number) => api.post<RunSummary>(`/runs/${runId}/retry`),
    onSuccess: (run) => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
      void queryClient.invalidateQueries({ queryKey: queryKeys.runs(run.project_id, run.kind) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.run(run.id) });
    },
  });
}

export function useRegenerateRecommendation(runId: number | null) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api.post<RunSummary>(`/runs/${runId}/recommendation`),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.run(runId ?? 0) });
    },
  });
}
