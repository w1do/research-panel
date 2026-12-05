import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { completedBrief, pendingBrief } from "@/test/brief-fixtures";

import { useBrief } from "./use-briefs";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

describe("useBrief polling", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("опрашивает бриф до финального статуса", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(pendingBrief))
      .mockResolvedValueOnce(jsonResponse(completedBrief));
    vi.stubGlobal("fetch", fetchMock);

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false, gcTime: Number.POSITIVE_INFINITY } },
    });
    function Wrapper({ children }: { children: ReactNode }) {
      return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
    }

    const { result } = renderHook(() => useBrief(7), { wrapper: Wrapper });

    await waitFor(() => expect(result.current.data?.status).toBe("pending"));
    await waitFor(() => expect(result.current.data?.status).toBe("success"), { timeout: 5000 });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  }, 10_000);
});
