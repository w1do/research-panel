import { BarChart3, FileText, HelpCircle, Search } from "lucide-react";

import { EmptyState } from "@/components/common/empty-state";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import type { AnalysisSerpPatterns } from "@/api/types";
import { formatPercent } from "@/lib/format";
import { hasAiOverview, hasPaa, serpFeatureLabel } from "@/lib/semrush";
import { cn } from "@/lib/utils";

import { SerpFeaturesPanel } from "./semrush-insights";

const PAGE_TYPE_LABELS: Record<string, string> = {
  main: "Главная",
  service: "Услуга",
  category: "Категория",
  article: "Статья",
};

function formatShare(value: number): string {
  return formatPercent(value * 100);
}

function lengthTone(value: number | null, min: number, max: number): string {
  if (value === null) return "text-subtle";
  return value >= min && value <= max ? "text-success" : "text-warning";
}

function LengthCard({
  title,
  avg,
  median,
  min,
  max,
}: {
  title: string;
  avg: number | null;
  median: number | null;
  min: number;
  max: number;
}) {
  return (
    <div className="rounded-lg border border-border bg-control p-3">
      <p className="flex items-center gap-1.5 text-[10px] text-subtle">
        <FileText className="size-3" />
        {title}
      </p>
      <div className="mt-2 flex items-baseline gap-3">
        <span className={cn("text-[20px] font-medium tracking-[-0.02em] tabular-nums", lengthTone(avg, min, max))}>
          {avg === null ? "—" : Math.round(avg)}
        </span>
        <span className="text-[11px] text-muted-foreground">
          медиана {median === null ? "—" : Math.round(median)}
        </span>
      </div>
      <p className="mt-1 text-[11px] text-muted-foreground">
        рекомендуется {min}–{max} символов
      </p>
    </div>
  );
}

function ShareRow({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <div className="flex items-center justify-between gap-2 text-[11px]">
        <span className="text-muted-foreground">{label}</span>
        <span className="tabular-nums text-foreground">{formatShare(value)}</span>
      </div>
      <Progress value={value * 100} className="mt-1.5 h-1" />
    </div>
  );
}

export function AnalysisSerp({
  patterns,
  projectId = null,
  query = null,
}: {
  patterns: AnalysisSerpPatterns;
  projectId?: number | null;
  query?: string | null;
}) {
  const features = patterns.serp_features ?? [];
  const paa = patterns.paa_present ?? hasPaa(features);
  const ai = patterns.ai_overview_present ?? hasAiOverview(features);
  const hasFeatures =
    features.length > 0 ||
    (patterns.paa_present !== null && patterns.paa_present !== undefined) ||
    (patterns.ai_overview_present !== null && patterns.ai_overview_present !== undefined);

  if (patterns.top_size === 0 && !hasFeatures) {
    return (
      <div className="space-y-3">
        <EmptyState
          icon={BarChart3}
          title="Нет данных по выдаче"
          description="SerpAPI не вернул органические результаты для этого прогона."
          compact
        />
        {projectId !== null ? (
          <SerpFeaturesPanel projectId={projectId} defaultKeyword={query} />
        ) : null}
      </div>
    );
  }

  const pageTypes = Object.entries(patterns.page_types).filter(([, count]) => count > 0);

  return (
    <div className="space-y-3">
      {hasFeatures ? (
        <section className="rounded-xl border border-border bg-surface-2 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-medium text-foreground">SERP-фичи SemRush</p>
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant={paa ? "info" : "outline"} className="font-normal">
                PAA: {paa ? "есть" : "нет"}
              </Badge>
              <Badge variant={ai ? "violet" : "outline"} className="font-normal">
                AI Overview: {ai ? "есть" : "нет"}
              </Badge>
            </div>
          </div>
          {features.length > 0 ? (
            <div className="mt-3 flex flex-wrap gap-1.5">
              {features.map((code) => (
                <span
                  key={code}
                  className="rounded-full border border-border bg-control px-2.5 py-1 text-[11px] text-muted-foreground"
                >
                  {serpFeatureLabel(code)}
                </span>
              ))}
            </div>
          ) : (
            <p className="mt-2 text-[11px] text-muted-foreground">
              Список SERP-фич источник не передал.
            </p>
          )}
        </section>
      ) : null}

      {patterns.top_size === 0 ? (
        <EmptyState
          icon={BarChart3}
          title="Нет данных по выдаче"
          description="SerpAPI не вернул органические результаты для этого прогона."
          compact
        />
      ) : (
        <>
          <div className="grid gap-3 lg:grid-cols-2">
        <section className="rounded-xl border border-border bg-surface-2 p-4">
          <div className="flex items-center justify-between gap-2">
            <p className="flex items-center gap-1.5 text-sm font-medium text-foreground">
              <FileText className="size-4 text-subtle" />
              Мета в ТОП-{patterns.top_size}
            </p>
            <Badge variant="outline" className="font-normal">
              {patterns.top_size} результатов
            </Badge>
          </div>
          <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
            <LengthCard
              title="Title"
              avg={patterns.avg_title_length}
              median={patterns.median_title_length}
              min={50}
              max={60}
            />
            <LengthCard
              title="Description"
              avg={patterns.avg_description_length}
              median={patterns.median_description_length}
              min={140}
              max={160}
            />
          </div>
          <div className="mt-3 space-y-2.5">
            <ShareRow label="Коммерческие и транзакционные" value={patterns.commercial_share} />
            <ShareRow label="Информационные" value={patterns.informational_share} />
            <ShareRow label="Запрос в title" value={patterns.keyword_in_title_share} />
          </div>
        </section>

        <section className="rounded-xl border border-border bg-surface-2 p-4">
          <p className="flex items-center gap-1.5 text-sm font-medium text-foreground">
            <BarChart3 className="size-4 text-accent" />
            Типы страниц в выдаче
          </p>
          <div className="mt-3 grid grid-cols-2 gap-2">
            {pageTypes.length > 0 ? (
              pageTypes.map(([type, count]) => (
                <div
                  key={type}
                  className="rounded-lg border border-border bg-control px-3 py-2"
                >
                  <p className="text-[10px] text-subtle">
                    {PAGE_TYPE_LABELS[type] ?? type}
                  </p>
                  <p className="mt-1 text-[18px] font-medium tabular-nums tracking-[-0.02em] text-foreground">
                    {count}
                  </p>
                </div>
              ))
            ) : (
              <p className="col-span-2 text-xs text-muted-foreground">Типы не распознаны.</p>
            )}
          </div>
          {patterns.repeated_domains.length > 0 ? (
            <div className="mt-4">
              <p className="text-[10px] text-subtle">
                Повторяются в ТОПе
              </p>
              <div className="mt-1.5 flex flex-wrap gap-1">
                {patterns.repeated_domains.map((domain) => (
                  <Badge key={domain} variant="outline" className="font-normal">
                    {domain}
                  </Badge>
                ))}
              </div>
            </div>
          ) : null}
        </section>
      </div>

      {patterns.frequent_title_terms.length > 0 ? (
        <section className="rounded-xl border border-border bg-surface-2 p-4">
          <p className="flex items-center gap-1.5 text-sm font-medium text-foreground">
            <Search className="size-4 text-subtle" />
            Частые термины в title
          </p>
          <div className="mt-2.5 flex flex-wrap gap-1.5">
            {patterns.frequent_title_terms.slice(0, 16).map((item) => (
              <span
                key={item.term}
                className="inline-flex items-center gap-1 rounded-full border border-border bg-control px-2.5 py-1 text-[11px] text-foreground"
              >
                {item.term}
                <span className="tabular-nums text-subtle">{item.count}</span>
              </span>
            ))}
          </div>
        </section>
      ) : null}

      {(patterns.questions.length > 0 || patterns.related_searches.length > 0) && (
        <div className="grid gap-3 lg:grid-cols-2">
          {patterns.questions.length > 0 ? (
            <section className="rounded-xl border border-border bg-surface-2 p-4">
              <p className="flex items-center gap-1.5 text-sm font-medium text-foreground">
                <HelpCircle className="size-4 text-accent" />
                Люди также спрашивают
              </p>
              <ul className="mt-2.5 space-y-1.5">
                {patterns.questions.map((question) => (
                  <li
                    key={question}
                    className="flex items-start gap-2 text-[11px] leading-relaxed text-muted-foreground"
                  >
                    <span className="mt-1.5 size-1 shrink-0 rounded-full bg-accent/70" />
                    {question}
                  </li>
                ))}
              </ul>
            </section>
          ) : null}

          {patterns.related_searches.length > 0 ? (
            <section className="rounded-xl border border-border bg-surface-2 p-4">
              <p className="flex items-center gap-1.5 text-sm font-medium text-foreground">
                <Search className="size-4 text-subtle" />
                Похожие запросы
              </p>
              <div className="mt-2.5 flex flex-wrap gap-1.5">
                {patterns.related_searches.map((search) => (
                  <span
                    key={search}
                    className="rounded-full border border-border bg-control px-2.5 py-1 text-[11px] text-muted-foreground"
                  >
                    {search}
                  </span>
                ))}
              </div>
            </section>
          ) : null}
        </div>
          )}
        </>
      )}

      {projectId !== null ? (
        <SerpFeaturesPanel projectId={projectId} defaultKeyword={query} />
      ) : null}
    </div>
  );
}
