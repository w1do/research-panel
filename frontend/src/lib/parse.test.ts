import { describe, expect, it } from "vitest";

import { parseQueries, parseUrlList } from "./parse";

describe("parseQueries", () => {
  it("разделяет по запятой и переводу строки, сохраняя порядок", () => {
    expect(parseQueries("купить квартиру\nремонт, дизайн")).toEqual([
      "купить квартиру",
      "ремонт",
      "дизайн",
    ]);
  });

  it("удаляет пустые значения и дубли без учёта регистра", () => {
    expect(parseQueries(" Сочи, сочи ,\n\n, Апартаменты; сочи")).toEqual([
      "Сочи",
      "Апартаменты",
    ]);
  });

  it("схлопывает лишние пробелы", () => {
    expect(parseQueries("  дом   у   моря  ")).toEqual(["дом у моря"]);
  });

  it("возвращает пустой массив для пустого ввода", () => {
    expect(parseQueries(" , \n ; ")).toEqual([]);
  });
});

describe("parseUrlList", () => {
  it("разбирает построчный список и убирает повторы", () => {
    expect(
      parseUrlList("https://a.ru\nhttps://b.ru\n https://a.ru \n\nhttps://c.ru"),
    ).toEqual(["https://a.ru", "https://b.ru", "https://c.ru"]);
  });

  it("поддерживает запятые и точки с запятой", () => {
    expect(parseUrlList("a.ru, b.ru; c.ru")).toEqual(["a.ru", "b.ru", "c.ru"]);
  });

  it("игнорирует пустые строки", () => {
    expect(parseUrlList("\n\n  \n")).toEqual([]);
  });
});
