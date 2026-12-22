import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { Competitor } from "@/api/types";
import { renderWithProviders } from "@/test/test-utils";

import { CompetitorsTable } from "./competitors-table";

const competitors: Competitor[] = [
  {
    id: 1,
    url: "https://manual.ru",
    domain: "manual.ru",
    is_valid: true,
    error: null,
    source: "manual",
    score: null,
    best_url: null,
    discovered_at: null,
    created_at: "2026-12-01T09:00:00Z",
  },
  {
    id: 2,
    url: "https://serp.ru",
    domain: "serp.ru",
    is_valid: true,
    error: null,
    source: "serp",
    score: 0.72,
    best_url: "https://serp.ru/services",
    discovered_at: "2026-12-05T09:00:00Z",
    created_at: "2026-12-01T09:00:00Z",
  },
  {
    id: 3,
    url: "https://auto.ru",
    domain: "auto.ru",
    is_valid: true,
    error: null,
    source: "auto",
    score: 0.91,
    best_url: null,
    discovered_at: "2026-12-05T09:00:00Z",
    created_at: "2026-12-01T09:00:00Z",
  },
];

describe("CompetitorsTable", () => {
  it("показывает источник, score и лучшую страницу", () => {
    renderWithProviders(<CompetitorsTable competitors={competitors} onDelete={vi.fn()} />);

    expect(screen.getByText("Вручную")).toBeInTheDocument();
    expect(screen.getByText("Из подбора")).toBeInTheDocument();
    expect(screen.getByText("Добавлен автоматически")).toBeInTheDocument();
    expect(screen.getByText("72%")).toBeInTheDocument();
    expect(screen.getByText("91%")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "https://serp.ru/services" })).toHaveAttribute(
      "href",
      "https://serp.ru/services",
    );
  });

  it("открывает обзор SemRush выбранного конкурента", async () => {
    const onInspect = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(
      <CompetitorsTable competitors={competitors} onDelete={vi.fn()} onInspect={onInspect} />,
    );

    await user.click(screen.getByRole("button", { name: "Обзор SemRush: serp.ru" }));
    expect(onInspect).toHaveBeenCalledWith(competitors[1]);
  });
});
