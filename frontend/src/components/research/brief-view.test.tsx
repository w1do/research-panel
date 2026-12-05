import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { completedBrief } from "@/test/brief-fixtures";
import { renderWithProviders } from "@/test/test-utils";

import { BriefView } from "./brief-view";

describe("BriefView", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("рендерит документ брифа и локальный чек-лист", async () => {
    const user = userEvent.setup();
    renderWithProviders(<BriefView brief={completedBrief} projectId={1} />);

    expect(screen.getAllByText("Пластиковые окна под ключ").length).toBeGreaterThan(0);
    expect(screen.getByText("Цены и комплектации")).toBeInTheDocument();
    expect(screen.getByText("Сколько длится монтаж?")).toBeInTheDocument();
    expect(screen.getByText("site1.ru")).toBeInTheDocument();
    expect(screen.getByText("Скопировать как Markdown")).toBeInTheDocument();
    expect(screen.getByText("Скачать .md")).toBeInTheDocument();

    const checkbox = screen.getAllByRole("checkbox")[0];
    expect(checkbox).not.toBeChecked();
    await user.click(checkbox);
    expect(checkbox).toBeChecked();
  });

  it("копирует бриф как Markdown", async () => {
    const user = userEvent.setup();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText },
    });
    renderWithProviders(<BriefView brief={completedBrief} projectId={1} />);

    await user.click(screen.getByRole("button", { name: "Скопировать как Markdown" }));

    expect(writeText).toHaveBeenCalledWith(expect.stringContaining("# Бриф:"));
    expect(writeText).toHaveBeenCalledWith(expect.stringContaining("## Структура"));
  });

  it("показывает ошибку invalid_response с сохранённым ответом и повтором", async () => {
    const onRetry = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(
      <BriefView
        brief={{
          ...completedBrief,
          status: "error",
          payload: null,
          error_code: "invalid_response",
          error: '{"raw":"ответ модели"}',
        }}
        projectId={1}
        onRetry={onRetry}
      />,
    );

    expect(screen.getByText("Модель вернула некорректный ответ")).toBeInTheDocument();
    expect(screen.getByText(/\{"raw":"ответ модели"\}/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Повторить" }));
    expect(onRetry).toHaveBeenCalled();
  });
});
