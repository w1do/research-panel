import { useMutation, useQuery } from "@tanstack/react-query";

import type { Admin, LoginPayload, LoginResponse } from "@/api/types";

import { api } from "../client";
import { queryKeys } from "../query-keys";

export function useLogin() {
  return useMutation({
    mutationFn: (payload: LoginPayload) => api.post<LoginResponse>("/auth/login", payload),
  });
}

export function useCurrentUser(enabled: boolean) {
  return useQuery({
    queryKey: queryKeys.me,
    queryFn: ({ signal }) => api.get<Admin>("/auth/me", signal),
    enabled,
    retry: false,
  });
}
