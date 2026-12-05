import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type {
  AppSettings,
  AppSettingsUpdate,
  LlmModel,
  ServiceCheck,
  ServiceName,
  ServiceSetting,
  ServiceUpdatePayload,
} from "@/api/types";

import { api } from "../client";
import { queryKeys } from "../query-keys";

export interface ServiceTestRequest {
  api_key?: string;
  base_url?: string;
  model?: string;
  proxy_url?: string;
}

export function useServiceSettings() {
  return useQuery({
    queryKey: queryKeys.services,
    queryFn: ({ signal }) => api.get<ServiceSetting[]>("/settings/services", signal),
  });
}

export function useLlmModels(enabled: boolean) {
  return useQuery({
    queryKey: queryKeys.llmModels,
    queryFn: ({ signal }) => api.get<LlmModel[]>("/settings/services/llm/models", signal),
    enabled,
    staleTime: 60_000,
    retry: false,
  });
}

export function useUpdateService() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ service, payload }: { service: ServiceName; payload: ServiceUpdatePayload }) =>
      api.patch<ServiceSetting>(`/settings/services/${service}`, payload),
    onSuccess: (setting) => {
      queryClient.setQueryData<ServiceSetting[]>(queryKeys.services, (settings) =>
        settings?.map((item) => (item.service === setting.service ? setting : item)),
      );
      queryClient.setQueryData(queryKeys.service(setting.service), setting);
      void queryClient.invalidateQueries({ queryKey: queryKeys.services });
      void queryClient.invalidateQueries({ queryKey: queryKeys.service(setting.service) });
    },
  });
}

export function useTestService() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      service,
      overrides,
    }: {
      service: ServiceName;
      overrides?: ServiceTestRequest;
    }) => api.post<ServiceCheck>(`/settings/services/${service}/test`, overrides),
    onSuccess: (_check, variables) => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.services });
      void queryClient.invalidateQueries({ queryKey: queryKeys.service(variables.service) });
    },
  });
}

export function useAppSettings() {
  return useQuery({
    queryKey: queryKeys.appSettings,
    queryFn: ({ signal }) => api.get<AppSettings>("/settings/app", signal),
  });
}

export function useUpdateAppSettings() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: AppSettingsUpdate) =>
      api.patch<AppSettings>("/settings/app", payload),
    onSuccess: (settings) => {
      queryClient.setQueryData(queryKeys.appSettings, settings);
    },
  });
}
