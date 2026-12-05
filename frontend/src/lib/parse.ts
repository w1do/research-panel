const SEPARATOR = /[,;\n\r]+/;

/**
 * Разбирает запросы из textarea: запятая, точка с запятой или перевод строки.
 * Пустые значения и дубли (без учёта регистра) отбрасываются, порядок сохраняется.
 */
export function parseQueries(input: string): string[] {
  const seen = new Set<string>();
  const queries: string[] = [];

  for (const raw of input.split(SEPARATOR)) {
    const value = raw.trim().replace(/\s+/g, " ");
    if (!value) continue;
    const dedupeKey = value.toLocaleLowerCase("ru-RU");
    if (seen.has(dedupeKey)) continue;
    seen.add(dedupeKey);
    queries.push(value);
  }

  return queries;
}

/**
 * Разбирает список URL построчно (допускаются запятые и точки с запятой).
 * Порядок сохраняется, повторы отбрасываются.
 */
export function parseUrlList(input: string): string[] {
  const seen = new Set<string>();
  const urls: string[] = [];

  for (const raw of input.split(SEPARATOR)) {
    const value = raw.trim();
    if (!value) continue;
    const dedupeKey = value.toLocaleLowerCase("ru-RU");
    if (seen.has(dedupeKey)) continue;
    seen.add(dedupeKey);
    urls.push(value);
  }

  return urls;
}
