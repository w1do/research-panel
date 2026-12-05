import { useQuery } from "@tanstack/react-query";

import type { SpendSummary } from "@/api/types";

import { api } from "../client";

export function useSpendSummary(period?: string | null) {
  return useQuery({
    queryKey: ["spend", period ?? "current"],
    queryFn: ({ signal }) =>
      api.get<SpendSummary>(`/spend${period ? `?period=${encodeURIComponent(period)}` : ""}`, signal),
  });
}
