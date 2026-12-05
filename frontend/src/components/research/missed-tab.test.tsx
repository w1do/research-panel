import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { MissedKeyword } from "@/api/types";
import { renderWithProviders } from "@/test/test-utils";

import { MissedTab } from "./missed-tab";

const items: MissedKeyword[] = [
  {
    keyword: "квартира в сочи с видом на море",
    volume: 2400,
    source: "keysso",
    covered_by: ["morskie-kvartiry.ru"],
    kind: "missed",
  },
  {
    keyword: "купить квартиру в сочи недорого",
    volume: 3600,
    source: "semrush",
    covered_by: [],
    kind: "tail",
  },
  {
    keyword: "новостройки сочи для семьи",
    volume: 800,
    source: "serpapi",
    covered_by: [],
    kind: "gap",
  },
];

describe("MissedTab", () => {
  it("фильтрует упущенные ключи по missed/tail/gap", async () => {
    const user = userEvent.setup();
    renderWithProviders(<MissedTab items={items} />);

    expect(screen.getByText("квартира в сочи с видом на море")).toBeInTheDocument();
    expect(screen.getByText("купить квартиру в сочи недорого")).toBeInTheDocument();
    expect(screen.getByText("новостройки сочи для семьи")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Хвосты/ }));
    await waitFor(() => {
      expect(screen.queryByText("квартира в сочи с видом на море")).not.toBeInTheDocument();
    });
    expect(screen.getByText("купить квартиру в сочи недорого")).toBeInTheDocument();
    expect(screen.queryByText("новостройки сочи для семьи")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Гэпы/ }));
    await waitFor(() => {
      expect(screen.getByText("новостройки сочи для семьи")).toBeInTheDocument();
    });
    expect(screen.queryByText("купить квартиру в сочи недорого")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Упущенные/ }));
    await waitFor(() => {
      expect(screen.getByText("квартира в сочи с видом на море")).toBeInTheDocument();
    });
  });
});
