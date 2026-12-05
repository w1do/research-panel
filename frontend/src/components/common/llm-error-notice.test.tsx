import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "@/test/test-utils";

import { LlmErrorNotice } from "./llm-error-notice";

describe("LlmErrorNotice", () => {
  it("для llm_not_configured ведёт в настройки LLM", () => {
    renderWithProviders(
      <LlmErrorNotice code="llm_not_configured" message="Нет ключа" projectId={1} />,
    );

    expect(screen.getByText("LLM не настроена")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Настроить LLM/ })).toHaveAttribute(
      "href",
      "/settings?project=1&tab=llm",
    );
  });

  it("для model_not_found предлагает выбрать модель", () => {
    renderWithProviders(<LlmErrorNotice code="model_not_found" message="Нет модели" />);

    expect(screen.getByText("Модель недоступна")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Настроить LLM/ })).toHaveAttribute(
      "href",
      "/settings?tab=llm",
    );
  });

  it("для unavailable показывает повтор", async () => {
    const onRetry = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(<LlmErrorNotice code="unavailable" onRetry={onRetry} />);

    await user.click(screen.getByRole("button", { name: "Повторить" }));
    expect(onRetry).toHaveBeenCalled();
  });

  it("для invalid_response показывает сохранённый ответ", () => {
    renderWithProviders(
      <LlmErrorNotice code="invalid_response" message='{"broken": true}' />,
    );

    expect(screen.getByText("Модель вернула некорректный ответ")).toBeInTheDocument();
    expect(screen.getByText("Сохранённый ответ")).toBeInTheDocument();
    expect(screen.getByText(/\{"broken": true\}/)).toBeInTheDocument();
  });
});
