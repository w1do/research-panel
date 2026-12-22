import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type {
  CandidateIdsPayload,
  CandidateRejectResult,
  Competitor,
  CompetitorDiscovery,
  CompetitorDiscoveryDetail,
  CompetitorDiscoveryStartPayload,
  CompetitorsAddResult,
  CompetitorsPayload,
} from "@/api/types";

import { api, ApiError } from "../client";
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

function isDiscoveryActive(status: string | undefined): boolean {
  return status === "pending" || status === "running";
}

export function useLatestDiscovery(projectId: number | null) {
  return useQuery({
    queryKey: queryKeys.latestDiscovery(projectId ?? 0),
    queryFn: async ({ signal }): Promise<CompetitorDiscoveryDetail | null> => {
      try {
        return await api.get<CompetitorDiscoveryDetail>(
          `/projects/${projectId}/competitors/discoveries/latest`,
          signal,
        );
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) return null;
        throw error;
      }
    },
    enabled: projectId !== null,
    retry: false,
    refetchInterval: (query) =>
      isDiscoveryActive(query.state.data?.status) ? 3000 : false,
  });
}

export function useDiscovery(projectId: number | null, discoveryId: number | null) {
  return useQuery({
    queryKey: queryKeys.discovery(projectId ?? 0, discoveryId ?? 0),
    queryFn: ({ signal }) =>
      api.get<CompetitorDiscoveryDetail>(
        `/projects/${projectId}/competitors/discoveries/${discoveryId}`,
        signal,
      ),
    enabled: projectId !== null && discoveryId !== null,
    retry: false,
    refetchInterval: (query) =>
      isDiscoveryActive(query.state.data?.status) ? 3000 : false,
  });
}

export function useStartDiscovery(projectId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: CompetitorDiscoveryStartPayload) =>
      api.post<CompetitorDiscovery>(`/projects/${projectId}/competitors/discover`, payload),
    onSuccess: (discovery) => {
      queryClient.setQueryData<CompetitorDiscoveryDetail | null>(
        queryKeys.latestDiscovery(projectId),
        (current) =>
          current && current.id === discovery.id
            ? current
            : { ...discovery, candidates: [] },
      );
      void queryClient.invalidateQueries({ queryKey: queryKeys.latestDiscovery(projectId) });
    },
  });
}

export function useRecalibrateDiscovery(projectId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () =>
      api.post<CompetitorDiscoveryDetail>(
        `/projects/${projectId}/competitor-discovery/recalibrate`,
      ),
    onSuccess: (discovery) => {
      queryClient.setQueryData(
        queryKeys.latestDiscovery(projectId),
        discovery,
      );
      void queryClient.invalidateQueries({ queryKey: queryKeys.latestDiscovery(projectId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.discovery(projectId, discovery.id) });
    },
  });
}

export function useAcceptCandidates(projectId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ candidateIds }: { candidateIds: number[]; discoveryId: number }) =>
      api.post<CompetitorsAddResult>(`/projects/${projectId}/competitors/candidates/accept`, {
        candidate_ids: candidateIds,
      } satisfies CandidateIdsPayload),
    onSuccess: (_result, variables) => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.competitors(projectId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.latestDiscovery(projectId) });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.discovery(projectId, variables.discoveryId),
      });
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
    },
  });
}

export function useRejectCandidates(projectId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ candidateIds }: { candidateIds: number[]; discoveryId: number }) =>
      api.post<CandidateRejectResult>(`/projects/${projectId}/competitors/candidates/reject`, {
        candidate_ids: candidateIds,
      } satisfies CandidateIdsPayload),
    onSuccess: (_result, variables) => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.latestDiscovery(projectId) });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.discovery(projectId, variables.discoveryId),
      });
    },
  });
}
