import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { MonitoringSeries } from "@/api/types";

import { MonitoringCharts } from "./monitoring-charts";

const emptySeries: MonitoringSeries = {
  project_id: 1,
  days: 30,
  query_id: null,
  own_domain: null,
  domains: [],
  points: [],
};

describe("MonitoringCharts", () => {
  it("рендерит плоские графики для пустой серии", () => {
    render(<MonitoringCharts series={emptySeries} />);

    expect(screen.getByText("Средняя позиция по доменам")).toBeInTheDocument();
    expect(screen.getByText("Видимость")).toBeInTheDocument();
    expect(screen.getByText("Число ключей")).toBeInTheDocument();
    expect(screen.getByText("Данных для графика пока нет")).toBeInTheDocument();
    expect(screen.getByText("Нет данных о видимости")).toBeInTheDocument();
    expect(screen.getByText("Нет данных о ключах")).toBeInTheDocument();
  });
});
