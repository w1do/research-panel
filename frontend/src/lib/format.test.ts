import { describe, expect, it } from "vitest";

import { deltaTone, formatDelta, formatModelName } from "./format";

describe("formatDelta", () => {
  it("добавляет знак к росту и падению", () => {
    expect(formatDelta(3)).toBe("+3");
    expect(formatDelta(-2)).toBe("−2");
    expect(formatDelta(1.5)).toBe("+1,5");
  });

  it("показывает ноль без знака", () => {
    expect(formatDelta(0)).toBe("0");
  });
});

describe("deltaTone", () => {
  it("для позиций меньшее значение считается улучшением", () => {
    expect(deltaTone(-2, true)).toBe("positive");
    expect(deltaTone(2, true)).toBe("negative");
  });

  it("для метрик большее значение считается улучшением", () => {
    expect(deltaTone(2)).toBe("positive");
    expect(deltaTone(-2)).toBe("negative");
    expect(deltaTone(0)).toBe("neutral");
  });
});

describe("formatModelName", () => {
  it("приводит идентификатор модели к читаемому виду", () => {
    expect(formatModelName("deepseek-v4.1-flash")).toBe("DeepSeek V4.1 Flash");
  });
});
