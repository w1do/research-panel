import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { recommendation } from "@/test/brief-fixtures";
import { renderWithProviders } from "@/test/test-utils";

import { RecommendationTab } from "./recommendation-tab";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function stubRun(rec = recommendation) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/api/runs/20")) {
        return jsonResponse({ id: 20, status: "success", recommendation: rec });
      }
      return jsonResponse({ error: { code: "not_found", message: "Not found", details: null } }, 404);
    }),
  );
}

describe("RecommendationTab: расширенная рекомендация", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("показывает стратегию, план кластеров, инсайты и быстрые улучшения", async () => {
    stubRun();
    const onCreateBrief = vi.fn();
    const onOpenCluster = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(
      <RecommendationTab
        runId={20}
        recommendation={recommendation}
        recommendationsCount={1}
        projectId={1}
        onCreateBrief={onCreateBrief}
        onOpenCluster={onOpenCluster}
      />,
    );

    expect(await screen.findByText("Стратегия ключей")).toBeInTheDocument();
    expect(screen.getByText("План по кластерам")).toBeInTheDocument();
    expect(screen.getByText("Быстрые улучшения")).toBeInTheDocument();
    expect(screen.getByText("Взять")).toBeInTheDocument();
    expect(screen.getByText("Избегать")).toBeInTheDocument();
    expect(screen.getByText("Не брать")).toBeInTheDocument();
    expect(screen.getByText("Лендинг")).toBeInTheDocument();
    expect(screen.getByText("Высокий")).toBeInTheDocument();
    expect(screen.getByText("План по свободному спросу")).toBeInTheDocument();
    expect(screen.getByText("Новая страница")).toBeInTheDocument();
    expect(screen.getByText("FAQ-блок")).toBeInTheDocument();
    expect(screen.getByText("Пропустить")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Кластер cluster-1" }));
    expect(onOpenCluster).toHaveBeenCalledWith("cluster-1");

    await user.click(screen.getAllByRole("button", { name: "Бриф" })[0]);
    expect(onCreateBrief).toHaveBeenCalledWith({
      keyword: "ии агенты для маркетплейсов",
      clusterId: "cluster-1",
    });

    await user.click(screen.getByRole("button", { name: "Бриф по кластеру" }));
    expect(onCreateBrief).toHaveBeenCalledWith({
      clusterId: "cluster-1",
      pageType: "landing",
    });
  });

  it("скрывает план свободного спроса в старых рекомендациях", async () => {
    const legacy = { ...recommendation, opportunity_plan: undefined };
    stubRun(legacy);
    renderWithProviders(
      <RecommendationTab
        runId={20}
        recommendation={legacy}
        recommendationsCount={1}
        projectId={1}
      />,
    );

    expect(await screen.findByText("Стратегия ключей")).toBeInTheDocument();
    expect(screen.queryByText("План по свободному спросу")).not.toBeInTheDocument();
  });

  it("показывает model_not_found с действием в настройки LLM", async () => {
    const failed = {
      ...recommendation,
      status: "error" as const,
      error_code: "model_not_found",
      error: "model not found",
    };
    stubRun(failed);
    renderWithProviders(
      <RecommendationTab
        runId={20}
        recommendation={failed}
        recommendationsCount={2}
        projectId={1}
      />,
    );

    expect(await screen.findByText("Модель недоступна")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Настроить LLM/ })).toHaveAttribute(
      "href",
      "/settings?project=1&tab=llm",
    );
  });
});
