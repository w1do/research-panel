import { describe, expect, it } from "vitest";

import { completedBrief } from "@/test/brief-fixtures";

import { briefFileName, buildBriefMarkdown } from "./brief-markdown";

describe("buildBriefMarkdown", () => {
  it("собирает markdown со всеми разделами брифа", () => {
    const markdown = buildBriefMarkdown(completedBrief);

    expect(markdown).toContain("# Бриф: пластиковые окна под ключ");
    expect(markdown).toContain("## Мета");
    expect(markdown).toContain("## Структура");
    expect(markdown).toContain("### Цены и комплектации — 500 слов");
    expect(markdown).toContain("## Конкуренты");
    expect(markdown).toContain("| site1.ru | 2 |");
    expect(markdown).toContain("- [ ] Проверить title");
  });

  it("формирует имя файла с ключом и id", () => {
    expect(briefFileName(completedBrief)).toBe(
      "brief-7-пластиковые-окна-под-ключ.md",
    );
  });
});
