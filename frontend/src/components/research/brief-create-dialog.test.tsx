import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { completedBrief, conceptCluster } from "@/test/brief-fixtures";
import { renderWithProviders } from "@/test/test-utils";

import { BriefCreateDialog } from "./brief-create-dialog";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

describe("BriefCreateDialog", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("создаёт бриф по кластеру с его типом страницы", async () => {
    const calls: { method: string; url: string; body: unknown }[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = typeof input === "string" ? input : input.toString();
        calls.push({
          method: init?.method ?? "GET",
          url,
          body: init?.body ? JSON.parse(String(init.body)) : undefined,
        });
        return jsonResponse(completedBrief, 202);
      }),
    );
    const onCreated = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(
      <BriefCreateDialog
        runId={20}
        projectId={1}
        open
        onOpenChange={() => undefined}
        cluster={conceptCluster}
        onCreated={onCreated}
      />,
    );

    expect(await screen.findByDisplayValue("купить окна")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Создать бриф" }));

    await waitFor(() => expect(onCreated).toHaveBeenCalledWith(completedBrief));
    expect(calls.find((call) => call.method === "POST")?.body).toEqual({
      cluster_id: "cluster-1",
      keyword: "купить окна",
      page_type: "landing",
    });
  });

  it("создаёт бриф по произвольному ключу", async () => {
    const calls: { method: string; body: unknown }[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
        calls.push({
          method: init?.method ?? "GET",
          body: init?.body ? JSON.parse(String(init.body)) : undefined,
        });
        return jsonResponse(completedBrief, 202);
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(
      <BriefCreateDialog
        runId={20}
        projectId={1}
        open
        onOpenChange={() => undefined}
        onCreated={() => undefined}
      />,
    );

    await user.type(screen.getByLabelText("Целевой ключ"), "окна в Сочи");
    await user.click(screen.getByRole("button", { name: "Создать бриф" }));

    await waitFor(() =>
      expect(calls.find((call) => call.method === "POST")?.body).toEqual({
        keyword: "окна в Сочи",
        page_type: "service",
      }),
    );
  });

  it("передаёт target_url существующей страницы", async () => {
    const calls: { method: string; body: unknown }[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
        calls.push({
          method: init?.method ?? "GET",
          body: init?.body ? JSON.parse(String(init.body)) : undefined,
        });
        return jsonResponse(completedBrief, 202);
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(
      <BriefCreateDialog
        runId={20}
        projectId={1}
        open
        onOpenChange={() => undefined}
        cluster={conceptCluster}
        onCreated={() => undefined}
      />,
    );

    await user.type(
      screen.getByLabelText("URL существующей страницы"),
      "https://own.ru/uslugi/okna",
    );
    await user.click(screen.getByRole("button", { name: "Создать бриф" }));

    await waitFor(() =>
      expect(calls.find((call) => call.method === "POST")?.body).toEqual({
        cluster_id: "cluster-1",
        keyword: "купить окна",
        page_type: "landing",
        target_url: "https://own.ru/uslugi/okna",
      }),
    );
  });

  it("показывает ошибку llm_not_configured со ссылкой на настройки", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse(
          {
            error: {
              code: "llm_not_configured",
              message: "LLM не настроена",
              details: null,
            },
          },
          422,
        ),
      ),
    );
    const user = userEvent.setup();
    renderWithProviders(
      <BriefCreateDialog
        runId={20}
        projectId={1}
        open
        onOpenChange={() => undefined}
        cluster={conceptCluster}
        onCreated={() => undefined}
      />,
    );

    await user.click(await screen.findByRole("button", { name: "Создать бриф" }));

    expect(await screen.findByText("LLM не настроена")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Настроить LLM/ })).toHaveAttribute(
      "href",
      "/modules?project=1&tab=llm",
    );
  });
});
