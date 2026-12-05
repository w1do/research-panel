import { useQuery } from "@tanstack/react-query";

import type { Region } from "@/api/types";

import { api } from "../client";
import { queryKeys } from "../query-keys";

export function useRegions() {
  return useQuery({
    queryKey: queryKeys.regions,
    queryFn: ({ signal }) => api.get<Region[]>("/meta/regions", signal),
    staleTime: Number.POSITIVE_INFINITY,
    gcTime: Number.POSITIVE_INFINITY,
  });
}
