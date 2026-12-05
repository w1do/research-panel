import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type {
  KeyQuery,
  Project,
  ProjectCreatePayload,
  ProjectUpdatePayload,
  QueriesPayload,
  QueryBulkResult,
  QueryUpdatePayload,
} from "@/api/types";

import { api } from "../client";
import { queryKeys } from "../query-keys";

export function useProjects() {
  return useQuery({
    queryKey: queryKeys.projects,
    queryFn: ({ signal }) => api.get<Project[]>("/projects", signal),
  });
}

export function useCreateProject() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: ProjectCreatePayload) => api.post<Project>("/projects", payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
    },
  });
}

export function useUpdateProject(projectId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: ProjectUpdatePayload) =>
      api.patch<Project>(`/projects/${projectId}`, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
    },
  });
}

export function useDeleteProject() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (projectId: number) => api.delete(`/projects/${projectId}`),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
    },
  });
}

export function useToggleProjectMonitoring() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ projectId, enabled }: { projectId: number; enabled: boolean }) =>
      api.patch<Project>(`/projects/${projectId}`, { monitoring_enabled: enabled }),
    onSuccess: (project) => {
      queryClient.setQueryData<Project[]>(queryKeys.projects, (projects) =>
        projects?.map((item) => (item.id === project.id ? project : item)),
      );
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
      void queryClient.invalidateQueries({
        queryKey: ["projects", project.id, "monitoring"],
      });
    },
  });
}

export function useAddQueries(projectId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: QueriesPayload) =>
      api.post<QueryBulkResult>(`/projects/${projectId}/queries`, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
    },
  });
}

export function useUpdateQuery(projectId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ queryId, payload }: { queryId: number; payload: QueryUpdatePayload }) =>
      api.patch<KeyQuery>(`/projects/${projectId}/queries/${queryId}`, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
    },
  });
}

export function useDeleteQuery(projectId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (queryId: number) => api.delete(`/projects/${projectId}/queries/${queryId}`),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
    },
  });
}
