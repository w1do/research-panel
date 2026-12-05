export const SOURCE_LABELS: Record<string, string> = {
  semrush_fullsearch: "SemRush широкое",
  semrush_related: "SemRush похожие",
  semrush_questions: "SemRush вопросы",
  keysso_similar: "Keys.so похожие",
  serp_suggest: "Подсказки",
  serp_related: "Похожие запросы",
  serp_paa: "Вопросы PAA",
  keysso_competitor: "Конкурент Keys.so",
  semrush_competitor: "Конкурент SemRush",
};

export function formatCpc(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return `${new Intl.NumberFormat("ru-RU", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(value)} $`;
}
