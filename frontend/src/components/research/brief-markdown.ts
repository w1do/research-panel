import type { ContentBrief } from "@/api/types";
import { INTENT_LABELS, PAGE_TYPE_LABELS } from "./analysis-labels";

function line(label: string, value: string | number | null | undefined): string {
  return `- **${label}:** ${value ?? "—"}`;
}

function list(items: string[]): string {
  return items.length > 0 ? items.map((item) => `- ${item}`).join("\n") : "_Нет данных_";
}

export function buildBriefMarkdown(brief: ContentBrief): string {
  const payload = brief.payload;
  if (!payload) {
    return `# Бриф: ${brief.target_keyword}\n\nСтатус: ${brief.status}\n\n${brief.error ?? "Данные ещё не готовы."}\n`;
  }

  const parts: string[] = [
    `# Бриф: ${payload.target_keyword}`,
    "",
    line("Тип страницы", PAGE_TYPE_LABELS[payload.page_type]),
    line("Интент", INTENT_LABELS[payload.search_intent]),
    line("URL", payload.url_slug),
    line("Объём", `${payload.total_word_count} слов`),
    "",
    "## Мета",
    line("Title", payload.meta_title),
    line("Description", payload.meta_description),
    line("H1", payload.h1),
    "",
    `**Почему такой интент:** ${payload.search_intent_reason}`,
    "",
    `**Почему такой объём:** ${payload.total_word_count_reason}`,
    "",
    "## Ключи",
    `**Основной:** ${payload.target_keyword}`,
    "",
    "**Второстепенные:**",
    list(payload.secondary_keywords),
    "",
    "**Длинный хвост:**",
    list(payload.long_tail_keywords),
    "",
    "## Структура",
  ];

  payload.outline.forEach((section) => {
    parts.push("", `### ${section.h2} — ${section.word_count} слов`);
    if (section.h3.length > 0) {
      parts.push("", "**H3:**", ...section.h3.map((heading) => `- ${heading}`));
    }
    if (section.key_points.length > 0) {
      parts.push("", "**Тезисы:**", ...section.key_points.map((point) => `- ${point}`));
    }
    if (section.keywords_to_use.length > 0) {
      parts.push("", `**Ключи:** ${section.keywords_to_use.join(", ")}`);
    }
  });

  parts.push("", "## Сущности и темы", list(payload.entities_and_topics), "", "## FAQ");
  if (payload.faq.length > 0) {
    payload.faq.forEach((item) => {
      parts.push(`### ${item.question}`, item.answer_hint, "");
    });
  } else {
    parts.push("_Нет данных_", "");
  }

  parts.push("## Конкуренты");
  if (payload.competitor_analysis.length > 0) {
    parts.push("| Домен | Позиция | Покрывает | Слабости | Улучшение |");
    parts.push("| --- | --- | --- | --- | --- |");
    payload.competitor_analysis.forEach((item) => {
      parts.push(
        `| ${item.domain} | ${item.position ?? "—"} | ${item.covers || "—"} | ${item.weaknesses || "—"} | ${item.improvement || "—"} |`,
      );
    });
  } else {
    parts.push("_Нет данных_");
  }

  parts.push(
    "",
    "## Дифференциация",
    list(payload.differentiation),
    "",
    "## Перелинковка",
    payload.internal_links.length > 0
      ? payload.internal_links.map((link) => `- **${link.anchor}** → ${link.target_hint}`).join("\n")
      : "_Нет данных_",
    "",
    "## Медиа и элементы",
    list(payload.media_and_elements),
    "",
    "## E-E-A-T",
    list(payload.eeat_signals),
    "",
    "## Schema.org",
    list(payload.schema_markup),
    "",
    "## Чек-лист",
    payload.checklist.length > 0
      ? payload.checklist.map((item) => `- [ ] ${item}`).join("\n")
      : "_Нет данных_",
    "",
  );

  return parts.join("\n");
}

export function briefFileName(brief: ContentBrief): string {
  const slug = brief.target_keyword
    .toLocaleLowerCase("ru-RU")
    .replace(/[^\p{L}\p{N}]+/gu, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 60);
  return `brief-${brief.id}${slug ? `-${slug}` : ""}.md`;
}
