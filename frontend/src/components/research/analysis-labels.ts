import type {
  AnalysisExcludedReason,
  AnalysisGapType,
  AnalysisIntent,
  AnalysisPageType,
  AnalysisPriority,
} from "@/api/types";

type BadgeVariant = "default" | "secondary" | "outline" | "success" | "warning" | "danger" | "info" | "violet";

export const INTENT_LABELS: Record<AnalysisIntent, string> = {
  commercial: "Коммерческий",
  transactional: "Готов купить",
  informational: "Информационный",
  navigational: "Навигационный",
};

export const INTENT_VARIANTS: Record<AnalysisIntent, BadgeVariant> = {
  commercial: "info",
  transactional: "success",
  informational: "secondary",
  navigational: "violet",
};

export const PRIORITY_LABELS: Record<AnalysisPriority, string> = {
  high: "Высокий",
  medium: "Средний",
  low: "Низкий",
};

export const PRIORITY_VARIANTS: Record<AnalysisPriority, BadgeVariant> = {
  high: "danger",
  medium: "warning",
  low: "secondary",
};

export const GAP_TYPE_LABELS: Record<AnalysisGapType, string> = {
  missing: "Нет в выдаче",
  weak: "Слабая позиция",
  strong: "Ниже лидера",
};

export const GAP_TYPE_VARIANTS: Record<AnalysisGapType, BadgeVariant> = {
  missing: "danger",
  weak: "warning",
  strong: "info",
};

export const EXCLUDED_REASON_LABELS: Record<AnalysisExcludedReason, string> = {
  off_topic: "Не по теме",
  navigational_brand: "Чужой бренд, навигация",
  single_competitor_noise: "Шум одного конкурента",
  ambiguous_stem: "Неоднозначное слово темы",
};

export const EXCLUDED_REASON_HINTS: Record<AnalysisExcludedReason, string> = {
  off_topic: "Ключ не соответствует тематике проекта.",
  navigational_brand: "Поиск конкретного бренда или сайта.",
  single_competitor_noise: "Ключ встречается только у одного домена и не подтверждает спрос.",
  ambiguous_stem: "Ключ совпал только с общим стемом темы без остальных слов.",
};

export const PAGE_TYPE_LABELS: Record<AnalysisPageType, string> = {
  landing: "Лендинг",
  service: "Услуга",
  category: "Категория",
  article: "Статья",
  faq: "Вопросы",
};

export const PAGE_TYPE_VARIANTS: Record<AnalysisPageType, BadgeVariant> = {
  landing: "violet",
  service: "default",
  category: "info",
  article: "secondary",
  faq: "outline",
};

export function priorityFromScore(score: number): AnalysisPriority {
  if (score >= 70) return "high";
  if (score >= 45) return "medium";
  return "low";
}

export function formatPriorityScore(score: number): string {
  return new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1 }).format(score);
}
