import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { DiffSummary, MonitoringDiff } from "@/api/types";

import { MonitoringDiffView } from "./monitoring-diff";

const summary: DiffSummary = {
  improved: 0,
  declined: 0,
  unchanged: 6,
  entered: 0,
  left: 0,
  meta_changed: 0,
  new_keywords: 0,
  lost_keywords: 0,
};

function buildDiff(overrides: Partial<MonitoringDiff>): MonitoringDiff {
  return {
    run_id: 40,
    previous_run_id: 39,
    query_id: 1,
    query: "купить квартиру в Сочи",
    created_at: "2026-12-02T00:03:00Z",
    previous_created_at: "2026-12-01T00:02:00Z",
    baseline: false,
    has_changes: false,
    summary,
    positions: [],
    serp_entered: [],
    serp_left: [],
    meta_changes: [],
    new_keywords: [],
    lost_keywords: [],
    ...overrides,
  };
}

describe("MonitoringDiffView", () => {
  it("показывает отсутствие динамики", () => {
    render(<MonitoringDiffView diff={buildDiff({ has_changes: false })} detail="minimal" />);
    expect(screen.getAllByText("Нет динамики").length).toBeGreaterThan(0);
  });

  it("помечает первый снимок как baseline", () => {
    render(
      <MonitoringDiffView
        diff={buildDiff({ baseline: true, previous_run_id: null, previous_created_at: null })}
        detail="minimal"
      />,
    );
    expect(screen.getByText("Первый снимок — сравнивать не с чем")).toBeInTheDocument();
  });
});
