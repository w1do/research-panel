import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { AnalysisExcludedKeyword } from "@/api/types";
import { renderWithProviders } from "@/test/test-utils";

import { AnalysisExcluded } from "./analysis-excluded";

const items: AnalysisExcludedKeyword[] = [
  { keyword: "ремонт подъезда", volume: 300, reason: "off_topic" },
  { keyword: "чужая компания", volume: 200, reason: "navigational_brand" },
  { keyword: "один конкурент", volume: 100, reason: "single_competitor_noise" },
  { keyword: "агент", volume: 900, reason: "ambiguous_stem" },
];

describe("AnalysisExcluded", () => {
  it("показывает все причины, включая неоднозначный стем темы", () => {
    renderWithProviders(<AnalysisExcluded items={items} />);

    expect(screen.getAllByText("Не по теме").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Чужой бренд, навигация").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Шум одного конкурента").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Неоднозначное слово темы").length).toBeGreaterThan(0);
    expect(
      screen.getByText(/Ключ совпал только с общим стемом темы/),
    ).toBeInTheDocument();
  });

  it("показывает полный разбор по причинам и размер выборки", () => {
    renderWithProviders(
      <AnalysisExcluded
        items={[
          { keyword: "ремонт подъезда", volume: 300, reason: "off_topic" },
          { keyword: "агент", volume: 900, reason: "ambiguous_stem" },
        ]}
        excludedByReason={{
          off_topic: 219,
          navigational_brand: 188,
          single_competitor_noise: 832,
          ambiguous_stem: 121,
        }}
      />,
    );

    expect(screen.getByText("219")).toBeInTheDocument();
    expect(screen.getByText("188")).toBeInTheDocument();
    expect(screen.getByText("832")).toBeInTheDocument();
    expect(screen.getByText("121")).toBeInTheDocument();
    expect(screen.getByText("показано 2 из 1360")).toBeInTheDocument();
  });

  it("без разбора по причинам считает по выборке и не показывает срез", () => {
    renderWithProviders(<AnalysisExcluded items={items} />);

    expect(screen.queryByText(/показано \d+ из \d+/)).not.toBeInTheDocument();
    expect(screen.getAllByText("1").length).toBeGreaterThan(0);
  });

  it("использует предупреждающий вариант для неоднозначного стема", () => {
    renderWithProviders(<AnalysisExcluded items={items} />);

    const badges = screen.getAllByText("Неоднозначное слово темы");
    expect(badges.some((badge) => badge.className.includes("bg-warning/10"))).toBe(true);
  });
});
