import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { Competitor, CompetitorsAddResult, CompetitorsPayload } from "@/api/types";

import { api } from "../client";
import { queryKeys } from "../query-keys";

export function useCompetitors(projectId: number | null) {
  return useQuery({
    queryKey: queryKeys.competitors(projectId ?? 0),
    queryFn: ({ signal }) => api.get<Competitor[]>(`/projects/${projectId}/competitors`, signal),
    enabled: projectId !== null,
  });
}

export function useAddCompetitors(projectId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: CompetitorsPayload) =>
      api.post<CompetitorsAddResult>(`/projects/${projectId}/competitors`, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.competitors(projectId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
    },
  });
}

export function useDeleteCompetitor(projectId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (competitorId: number) =>
      api.delete(`/projects/${projectId}/competitors/${competitorId}`),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.competitors(projectId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
    },
  });
}
