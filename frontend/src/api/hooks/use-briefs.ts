import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { ContentBrief, ContentBriefCreatePayload } from "@/api/types";

import { api } from "../client";
import { queryKeys } from "../query-keys";

const PENDING_POLL_MS = 3000;

export function useBriefs(runId: number, enabled = true) {
  return useQuery({
    queryKey: queryKeys.briefs(runId),
    queryFn: ({ signal }) => api.get<ContentBrief[]>(`/runs/${runId}/briefs`, signal),
    enabled: runId > 0 && enabled,
    refetchInterval: (query) =>
      query.state.data?.some((brief) => brief.status === "pending") ? PENDING_POLL_MS : false,
  });
}

export function useBrief(briefId: number | null) {
  return useQuery({
    queryKey: queryKeys.brief(briefId ?? 0),
    queryFn: ({ signal }) => api.get<ContentBrief>(`/briefs/${briefId}`, signal),
    enabled: briefId !== null,
    refetchInterval: (query) =>
      query.state.data?.status === "pending" ? PENDING_POLL_MS : false,
  });
}

export function useCreateBrief(runId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: ContentBriefCreatePayload) =>
      api.post<ContentBrief>(`/runs/${runId}/briefs`, payload),
    onSuccess: (brief) => {
      queryClient.setQueryData(queryKeys.brief(brief.id), brief);
      void queryClient.invalidateQueries({ queryKey: queryKeys.briefs(runId) });
    },
  });
}
