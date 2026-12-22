import {
  CheckSquare,
  ClipboardCopy,
  Download,
  FileText,
  Link2,
  Loader2,
  ListChecks,
  Sparkles,
} from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { toast } from "sonner";

import { LlmErrorNotice } from "@/components/common/llm-error-notice";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { ContentBrief, RunAnalysis } from "@/api/types";
import { formatDateTime, formatModelName, formatNumber } from "@/lib/format";
import { hasAiOverview, hasPaa } from "@/lib/semrush";
import { cn } from "@/lib/utils";

import { INTENT_LABELS, PAGE_TYPE_LABELS } from "./analysis-labels";
import { KdBadge } from "./analysis-metrics";
import { formatCpc } from "./analysis-sources";
import { briefFileName, buildBriefMarkdown } from "./brief-markdown";
import { IntentBadges, SerpFeatureBadges, TrendBars } from "./semrush-insights";

interface BriefViewProps {
  brief: ContentBrief;
  projectId: number | null;
  onRetry?: () => void;
  isRetrying?: boolean;
  analysis?: RunAnalysis | null;
}

function BriefSection({
  title,
  icon: Icon,
  children,
}: {
  title: string;
  icon: typeof FileText;
  children: ReactNode;
}) {
  return (
    <section className="rounded-xl border border-border bg-surface-2 p-4">
      <p className="flex items-center gap-1.5 text-sm font-medium text-foreground">
        <Icon className="size-4 text-subtle" />
        {title}
      </p>
      <div className="mt-3">{children}</div>
    </section>
  );
}

function Chips({ items }: { items: string[] }) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {items.map((item) => (
        <span
          key={item}
          className="rounded-full border border-border bg-control px-2.5 py-1 text-[11px] text-muted-foreground"
        >
          {item}
        </span>
      ))}
    </div>
  );
}

function ListBlock({ items }: { items: string[] }) {
  return (
    <ul className="space-y-1.5">
      {items.map((item) => (
        <li key={item} className="flex items-start gap-2 text-xs leading-relaxed text-muted-foreground">
          <span className="mt-1.5 size-1 shrink-0 rounded-full bg-primary/60" />
          {item}
        </li>
      ))}
    </ul>
  );
}

function downloadMarkdown(brief: ContentBrief) {
  const blob = new Blob([buildBriefMarkdown(brief)], { type: "text/markdown;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = briefFileName(brief);
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 0);
}

export function BriefView({ brief, projectId, onRetry, isRetrying, analysis }: BriefViewProps) {
  const [checked, setChecked] = useState<Set<number>>(new Set());

  useEffect(() => {
    setChecked(new Set());
  }, [brief.id]);

  const toggle = (index: number) => {
    setChecked((current) => {
      const next = new Set(current);
      if (next.has(index)) next.delete(index);
      else next.add(index);
      return next;
    });
  };

  if (brief.status === "pending") {
    return (
      <div className="flex items-center gap-3 rounded-xl border border-border bg-surface-2 px-4 py-4">
        <Loader2 className="size-4 shrink-0 animate-spin text-primary" />
        <div>
          <p className="text-sm font-medium text-foreground">Генерируем бриф</p>
          <p className="mt-0.5 text-xs text-muted-foreground">
            LLM собирает структуру, мета и чек-лист. Статус обновится автоматически.
          </p>
        </div>
      </div>
    );
  }

  if (brief.status === "error") {
    return (
      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          <span className="font-medium text-foreground">{brief.target_keyword}</span>
          <Badge variant="outline" className="font-normal">
            {PAGE_TYPE_LABELS[brief.page_type]}
          </Badge>
          <span>{formatModelName(brief.model)}</span>
          <span>{formatDateTime(brief.created_at)}</span>
        </div>
        <LlmErrorNotice
          code={brief.error_code}
          message={brief.error}
          projectId={projectId}
          onRetry={onRetry}
          isRetrying={isRetrying}
        />
      </div>
    );
  }

  const payload = brief.payload;
  if (!payload) {
    return (
      <div className="rounded-xl border border-warning/20 bg-warning/[0.04] px-4 py-3 text-xs text-muted-foreground">
        Бриф завершён, но данные пусты.
      </div>
    );
  }

  const markdown = buildBriefMarkdown(brief);
  const contextKeyword = analysis?.keywords.find(
    (item) =>
      item.keyword.toLocaleLowerCase("ru-RU") === payload.target_keyword.toLocaleLowerCase("ru-RU"),
  );
  const contextFeatures = Array.from(
    new Set([
      ...(contextKeyword?.serp_features ?? []),
      ...(analysis?.serp_patterns.serp_features ?? []),
    ]),
  );
  const contextPaa = analysis?.serp_patterns.paa_present ?? hasPaa(contextFeatures);
  const contextAi = analysis?.serp_patterns.ai_overview_present ?? hasAiOverview(contextFeatures);
  const hasContext = Boolean(
    analysis &&
      (contextKeyword ||
        contextFeatures.length > 0 ||
        analysis.serp_patterns.paa_present !== null &&
          analysis.serp_patterns.paa_present !== undefined ||
        analysis.serp_patterns.ai_overview_present !== null &&
          analysis.serp_patterns.ai_overview_present !== undefined),
  );

  const copyMarkdown = async () => {
    try {
      await navigator.clipboard.writeText(markdown);
      toast.success("Markdown скопирован");
    } catch {
      toast.error("Не удалось скопировать Markdown");
    }
  };

  return (
    <article className="space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-3 rounded-xl border border-border bg-surface-2 px-4 py-3">
        <div className="min-w-0">
          <p className="text-[10px] text-subtle">
            Контент-бриф
          </p>
          <h3 className="mt-1 truncate text-[15px] font-semibold text-foreground">
            {payload.target_keyword}
          </h3>
          <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
            <Badge variant="success" className="font-normal">
              Готов
            </Badge>
            <Badge variant="outline" className="font-normal">
              {PAGE_TYPE_LABELS[payload.page_type]}
            </Badge>
            <Badge variant="secondary" className="font-normal">
              {INTENT_LABELS[payload.search_intent]}
            </Badge>
            <span className="text-[11px] text-muted-foreground">{formatModelName(brief.model)}</span>
            <span className="text-[11px] text-muted-foreground">
              {formatDateTime(brief.created_at)}
            </span>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button type="button" variant="secondary" size="sm" onClick={() => void copyMarkdown()}>
            <ClipboardCopy />
            Скопировать как Markdown
          </Button>
          <Button type="button" variant="ghost" size="sm" onClick={() => downloadMarkdown(brief)}>
            <Download />
            Скачать .md
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3">
        <section className="rounded-xl border border-border bg-surface-2 p-4">
          <p className="eyebrow">Title</p>
          <p className="mt-1.5 text-sm font-medium leading-snug text-foreground">
            {payload.meta_title}
          </p>
          <p className="mt-1.5 text-[11px] tabular-nums text-muted-foreground">
            {payload.meta_title.length} символов
          </p>
        </section>
        <section className="rounded-xl border border-border bg-surface-2 p-4">
          <p className="eyebrow">Description</p>
          <p className="mt-1.5 text-sm leading-relaxed text-foreground">
            {payload.meta_description}
          </p>
          <p className="mt-1.5 text-[11px] tabular-nums text-muted-foreground">
            {payload.meta_description.length} символов
          </p>
        </section>
      </div>

      {hasContext ? (
        <BriefSection title="Контекст брифа" icon={Sparkles}>
          <div className="space-y-3">
            {contextKeyword ? (
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-6">
                <div className="rounded-lg border border-border bg-control px-3 py-2">
                  <p className="text-[10px] text-subtle">Объём</p>
                  <p className="mt-1 text-[15px] font-medium tabular-nums text-foreground">
                    {contextKeyword.volume === null ? "—" : formatNumber(contextKeyword.volume)}
                  </p>
                </div>
                <div className="rounded-lg border border-border bg-control px-3 py-2">
                  <p className="text-[10px] text-subtle">Kd</p>
                  <p className="mt-1 text-[15px] font-medium tabular-nums text-foreground">
                    <KdBadge value={contextKeyword.difficulty} />
                  </p>
                </div>
                <div className="rounded-lg border border-border bg-control px-3 py-2">
                  <p className="text-[10px] text-subtle">CPC</p>
                  <p className="mt-1 text-[15px] font-medium tabular-nums text-foreground">
                    {formatCpc(contextKeyword.cpc)}
                  </p>
                </div>
                <div className="rounded-lg border border-border bg-control px-3 py-2">
                  <p className="text-[10px] text-subtle">Трафик</p>
                  <p className="mt-1 text-[15px] font-medium tabular-nums text-foreground">
                    {contextKeyword.traffic === null || contextKeyword.traffic === undefined
                      ? "—"
                      : formatNumber(contextKeyword.traffic)}
                  </p>
                </div>
                <div className="rounded-lg border border-border bg-control px-3 py-2">
                  <p className="text-[10px] text-subtle">Позиция</p>
                  <p className="mt-1 text-[15px] font-medium tabular-nums text-foreground">
                    {contextKeyword.own_position ?? "—"}
                    {contextKeyword.position_previous !== null &&
                    contextKeyword.position_previous !== undefined ? (
                      <span className="ml-1.5 text-[10px] font-normal text-subtle">
                        было {contextKeyword.position_previous}
                      </span>
                    ) : null}
                  </p>
                </div>
                <div className="rounded-lg border border-border bg-control px-3 py-2">
                  <p className="text-[10px] text-subtle">Интенты</p>
                  <div className="mt-1">
                    <IntentBadges intents={contextKeyword.intents} />
                  </div>
                </div>
              </div>
            ) : null}
            {contextKeyword?.trends && contextKeyword.trends.length > 0 ? (
              <div>
                <p className="text-[10px] text-subtle">Динамика спроса, 12 месяцев</p>
                <div className="mt-1">
                  <TrendBars trends={contextKeyword.trends} />
                </div>
              </div>
            ) : null}
            {contextFeatures.length > 0 ||
            analysis?.serp_patterns.paa_present !== null &&
              analysis?.serp_patterns.paa_present !== undefined ||
            analysis?.serp_patterns.ai_overview_present !== null &&
              analysis?.serp_patterns.ai_overview_present !== undefined ? (
              <div className="space-y-2">
                <p className="text-[10px] text-subtle">SERP-фичи</p>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant={contextPaa ? "info" : "outline"} className="font-normal">
                    PAA: {contextPaa ? "есть" : "нет"}
                  </Badge>
                  <Badge variant={contextAi ? "violet" : "outline"} className="font-normal">
                    AI Overview: {contextAi ? "есть" : "нет"}
                  </Badge>
                </div>
                {contextFeatures.length > 0 ? (
                  <SerpFeatureBadges features={contextFeatures} max={8} />
                ) : null}
              </div>
            ) : null}
          </div>
        </BriefSection>
      ) : null}

      <section className="rounded-xl border border-border bg-surface-2 p-4">
        <p className="eyebrow">H1</p>
        <p className="mt-1.5 text-[15px] font-semibold leading-snug text-foreground">
          {payload.h1}
        </p>
        <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-muted-foreground">
          <span>
            URL: <span className="font-mono text-foreground">{payload.url_slug}</span>
          </span>
          <span>Объём: {payload.total_word_count} слов</span>
        </div>
      </section>

      <div className="grid grid-cols-1 gap-3">
        <BriefSection title="Ключи" icon={FileText}>
          <div className="space-y-2.5">
            <p className="text-xs text-muted-foreground">
              Основной: <span className="text-foreground">{payload.target_keyword}</span>
            </p>
            {payload.secondary_keywords.length > 0 ? (
              <div>
                <p className="mb-1.5 text-[10px] text-subtle">
                  Второстепенные
                </p>
                <Chips items={payload.secondary_keywords} />
              </div>
            ) : null}
            {payload.long_tail_keywords.length > 0 ? (
              <div>
                <p className="mb-1.5 text-[10px] text-subtle">
                  Длинный хвост
                </p>
                <Chips items={payload.long_tail_keywords} />
              </div>
            ) : null}
            <p className="text-[11px] leading-relaxed text-muted-foreground">
              {payload.search_intent_reason}
            </p>
          </div>
        </BriefSection>

        <BriefSection title="Объём" icon={ListChecks}>
          <p className="text-[24px] font-medium leading-none tracking-[-0.02em] tabular-nums text-foreground">
            {payload.total_word_count}
            <span className="ml-1 text-xs font-normal text-muted-foreground">слов</span>
          </p>
          <p className="mt-1 text-[11px] leading-relaxed text-muted-foreground">
            {payload.total_word_count_reason}
          </p>
        </BriefSection>
      </div>

      {payload.outline.length > 0 ? (
        <BriefSection title="Структура страницы" icon={ListChecks}>
          <ol className="space-y-3">
            {payload.outline.map((section, index) => (
              <li
                key={`${section.h2}-${index}`}
                className="rounded-lg border border-border bg-control p-3"
              >
                <div className="flex items-start justify-between gap-2">
                  <p className="flex items-start gap-2 text-[13px] font-medium text-foreground">
                    <span className="mt-0.5 inline-flex size-4 shrink-0 items-center justify-center rounded bg-surface-3 text-[10px] tabular-nums text-muted-foreground">
                      {index + 1}
                    </span>
                    {section.h2}
                  </p>
                  {section.word_count > 0 ? (
                    <Badge variant="outline" className="shrink-0 font-normal">
                      {section.word_count} слов
                    </Badge>
                  ) : null}
                </div>
                {section.h3.length > 0 ? (
                  <div className="mt-2 pl-6">
                    <p className="text-[10px] text-subtle">
                      H3
                    </p>
                    <ul className="mt-1 space-y-1 text-xs text-muted-foreground">
                      {section.h3.map((heading) => (
                        <li key={heading}>— {heading}</li>
                      ))}
                    </ul>
                  </div>
                ) : null}
                {section.key_points.length > 0 ? (
                  <ul className="mt-2 space-y-1 pl-6 text-xs leading-relaxed text-muted-foreground">
                    {section.key_points.map((point) => (
                      <li
                        key={point}
                        className="relative before:absolute before:-left-3 before:top-[0.55em] before:size-1 before:rounded-full before:bg-primary/50"
                      >
                        {point}
                      </li>
                    ))}
                  </ul>
                ) : null}
                {section.keywords_to_use.length > 0 ? (
                  <div className="mt-2 pl-6">
                    <Chips items={section.keywords_to_use} />
                  </div>
                ) : null}
              </li>
            ))}
          </ol>
        </BriefSection>
      ) : null}

      {payload.entities_and_topics.length > 0 ? (
        <BriefSection title="Сущности и темы" icon={Sparkles}>
          <Chips items={payload.entities_and_topics} />
        </BriefSection>
      ) : null}

      {payload.faq.length > 0 ? (
        <BriefSection title="FAQ" icon={CheckSquare}>
          <div className="space-y-2">
            {payload.faq.map((item) => (
              <div key={item.question} className="rounded-lg border border-border bg-control p-2.5">
                <p className="text-xs font-medium text-foreground">{item.question}</p>
                <p className="mt-1 text-[11px] leading-relaxed text-muted-foreground">
                  {item.answer_hint}
                </p>
              </div>
            ))}
          </div>
        </BriefSection>
      ) : null}

      {payload.competitor_analysis.length > 0 ? (
        <BriefSection title="Разбор конкурентов" icon={FileText}>
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead>Домен</TableHead>
                  <TableHead>Поз.</TableHead>
                  <TableHead>Покрывает</TableHead>
                  <TableHead>Слабости</TableHead>
                  <TableHead>Улучшение</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {payload.competitor_analysis.map((competitor) => (
                  <TableRow key={competitor.domain}>
                    <TableCell className="font-medium text-foreground">
                      {competitor.domain}
                    </TableCell>
                    <TableCell className="tabular-nums text-muted-foreground">
                      {competitor.position ?? "—"}
                    </TableCell>
                    <TableCell className="min-w-32 text-[11px] text-muted-foreground">
                      {competitor.covers || "—"}
                    </TableCell>
                    <TableCell className="min-w-32 text-[11px] text-muted-foreground">
                      {competitor.weaknesses || "—"}
                    </TableCell>
                    <TableCell className="min-w-32 text-[11px] text-muted-foreground">
                      {competitor.improvement || "—"}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </BriefSection>
      ) : null}

      {payload.differentiation.length > 0 ? (
        <BriefSection title="Дифференциация" icon={Sparkles}>
          <ListBlock items={payload.differentiation} />
        </BriefSection>
      ) : null}

      {payload.internal_links.length > 0 ? (
        <BriefSection title="Перелинковка" icon={Link2}>
          <div className="space-y-1.5">
            {payload.internal_links.map((link) => (
              <div key={`${link.anchor}-${link.target_hint}`} className="text-xs text-muted-foreground">
                <span className="text-foreground">{link.anchor}</span> → {link.target_hint}
              </div>
            ))}
          </div>
        </BriefSection>
      ) : null}

      <div className="grid grid-cols-1 gap-3">
        {payload.media_and_elements.length > 0 ? (
          <BriefSection title="Медиа и элементы" icon={FileText}>
            <ListBlock items={payload.media_and_elements} />
          </BriefSection>
        ) : null}
        {payload.eeat_signals.length > 0 ? (
          <BriefSection title="E-E-A-T" icon={CheckSquare}>
            <ListBlock items={payload.eeat_signals} />
          </BriefSection>
        ) : null}
        {payload.schema_markup.length > 0 ? (
          <BriefSection title="Schema.org" icon={FileText}>
            <Chips items={payload.schema_markup} />
          </BriefSection>
        ) : null}
      </div>

      {payload.checklist.length > 0 ? (
        <BriefSection title="Чек-лист" icon={CheckSquare}>
          <div className="space-y-1.5">
            {payload.checklist.map((item, index) => (
              <label
                key={`${item}-${index}`}
                className="flex cursor-pointer items-start gap-2 text-xs leading-relaxed text-muted-foreground"
              >
                <input
                  type="checkbox"
                  checked={checked.has(index)}
                  onChange={() => toggle(index)}
                  className="mt-0.5 size-3.5 accent-primary"
                />
                <span className={cn(checked.has(index) && "text-subtle line-through")}>
                  {item}
                </span>
              </label>
            ))}
          </div>
        </BriefSection>
      ) : null}
    </article>
  );
}
