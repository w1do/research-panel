import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { CompetitorDiscoveryDetail } from "@/api/types";

import { useLatestDiscovery } from "./use-competitors";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function discovery(status: "pending" | "success"): CompetitorDiscoveryDetail {
  return {
    id: 5,
    project_id: 1,
    status,
    mode: "semrush",
    error: null,
    source_statuses: {},
    stats: {},
    created_at: "2026-12-05T09:00:00Z",
    started_at: "2026-12-05T09:00:01Z",
    finished_at: status === "success" ? "2026-12-05T09:00:05Z" : null,
    candidates: [],
  };
}

describe("useLatestDiscovery", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("опрашивает поиск до финального статуса", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(discovery("pending")))
      .mockResolvedValueOnce(jsonResponse(discovery("success")));
    vi.stubGlobal("fetch", fetchMock);

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false, gcTime: Number.POSITIVE_INFINITY } },
    });
    function Wrapper({ children }: { children: ReactNode }) {
      return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
    }

    const { result } = renderHook(() => useLatestDiscovery(1), { wrapper: Wrapper });

    await waitFor(() => expect(result.current.data?.status).toBe("pending"));
    await waitFor(() => expect(result.current.data?.status).toBe("success"), { timeout: 5000 });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  }, 10_000);
});
