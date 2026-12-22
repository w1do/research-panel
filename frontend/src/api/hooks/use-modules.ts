import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { Module, ModuleList, ModuleTestResult, ModuleUpdatePayload } from "@/api/types";

import { api } from "../client";
import { queryKeys } from "../query-keys";

function patchModuleState(module: Module, enabled: boolean): Module {
  const state = !enabled
    ? "paused"
    : module.configured
      ? module.last_check && module.last_check.status !== "ok"
        ? "error"
        : "ok"
      : "unconfigured";
  return { ...module, enabled, state };
}

export function useModules() {
  return useQuery({
    queryKey: queryKeys.modules,
    queryFn: ({ signal }) => api.get<ModuleList>("/modules", signal),
  });
}

export function useUpdateModule() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: ModuleUpdatePayload }) =>
      api.patch<Module>(`/modules/${id}`, payload),
    onMutate: async ({ id, payload }) => {
      await queryClient.cancelQueries({ queryKey: queryKeys.modules });
      const previous = queryClient.getQueryData<ModuleList>(queryKeys.modules);
      const enabled = payload.enabled;
      if (previous && typeof enabled === "boolean") {
        queryClient.setQueryData<ModuleList>(queryKeys.modules, {
          items: previous.items.map((module) =>
            module.id === id ? patchModuleState(module, enabled) : module,
          ),
        });
      }
      return { previous };
    },
    onError: (_error, _variables, context) => {
      if (context?.previous) {
        queryClient.setQueryData(queryKeys.modules, context.previous);
      }
    },
    onSuccess: (module) => {
      queryClient.setQueryData<ModuleList>(queryKeys.modules, (current) =>
        current
          ? { items: current.items.map((item) => (item.id === module.id ? module : item)) }
          : current,
      );
      queryClient.setQueryData(queryKeys.module(module.id), module);
    },
    onSettled: (_data, _error, variables) => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.modules });
      void queryClient.invalidateQueries({ queryKey: queryKeys.module(variables.id) });
    },
  });
}

export function useTestModule() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.post<ModuleTestResult>(`/modules/${id}/test`),
    onSuccess: (_result, id) => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.modules });
      void queryClient.invalidateQueries({ queryKey: queryKeys.module(id) });
    },
  });
}
