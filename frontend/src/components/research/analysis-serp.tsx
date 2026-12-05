import { BarChart3, FileText, HelpCircle, Search } from "lucide-react";

import { EmptyState } from "@/components/common/empty-state";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import type { AnalysisSerpPatterns } from "@/api/types";
import { formatPercent } from "@/lib/format";
import { cn } from "@/lib/utils";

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
  if (value === null) return "text-muted-foreground/50";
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
    <div className="rounded-lg border border-white/[0.06] bg-black/20 p-3">
      <p className="flex items-center gap-1.5 text-[10px] uppercase tracking-[0.14em] text-muted-foreground/60">
        <FileText className="size-3" />
        {title}
      </p>
      <div className="mt-2 flex items-baseline gap-3">
        <span className={cn("text-xl font-semibold tabular-nums", lengthTone(avg, min, max))}>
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
        <span className="tabular-nums text-foreground/80">{formatShare(value)}</span>
      </div>
      <Progress value={value * 100} className="mt-1.5 h-1" />
    </div>
  );
}

export function AnalysisSerp({ patterns }: { patterns: AnalysisSerpPatterns }) {
  if (patterns.top_size === 0) {
    return (
      <EmptyState
        icon={BarChart3}
        title="Нет данных по выдаче"
        description="SerpAPI не вернул органические результаты для этого прогона."
        compact
      />
    );
  }

  const pageTypes = Object.entries(patterns.page_types).filter(([, count]) => count > 0);

  return (
    <div className="space-y-3">
      <div className="grid gap-3 lg:grid-cols-2">
        <section className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-4">
          <div className="flex items-center justify-between gap-2">
            <p className="flex items-center gap-1.5 text-sm font-medium text-foreground">
              <FileText className="size-4 text-primary" />
              Мета в ТОП-{patterns.top_size}
            </p>
            <Badge variant="outline" className="font-normal">
              {patterns.top_size} результатов
            </Badge>
          </div>
          <div className="mt-3 grid gap-2 sm:grid-cols-2">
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

        <section className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-4">
          <p className="flex items-center gap-1.5 text-sm font-medium text-foreground">
            <BarChart3 className="size-4 text-accent" />
            Типы страниц в выдаче
          </p>
          <div className="mt-3 grid grid-cols-2 gap-2">
            {pageTypes.length > 0 ? (
              pageTypes.map(([type, count]) => (
                <div
                  key={type}
                  className="rounded-lg border border-white/[0.06] bg-black/20 px-3 py-2"
                >
                  <p className="text-[10px] uppercase tracking-[0.12em] text-muted-foreground/60">
                    {PAGE_TYPE_LABELS[type] ?? type}
                  </p>
                  <p className="mt-1 text-lg font-semibold tabular-nums text-foreground">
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
              <p className="text-[10px] uppercase tracking-[0.14em] text-muted-foreground/60">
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
        <section className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-4">
          <p className="flex items-center gap-1.5 text-sm font-medium text-foreground">
            <Search className="size-4 text-primary" />
            Частые термины в title
          </p>
          <div className="mt-2.5 flex flex-wrap gap-1.5">
            {patterns.frequent_title_terms.slice(0, 16).map((item) => (
              <span
                key={item.term}
                className="inline-flex items-center gap-1 rounded-full border border-white/[0.07] bg-black/20 px-2.5 py-1 text-[11px] text-foreground/80"
              >
                {item.term}
                <span className="tabular-nums text-muted-foreground/60">{item.count}</span>
              </span>
            ))}
          </div>
        </section>
      ) : null}

      {(patterns.questions.length > 0 || patterns.related_searches.length > 0) && (
        <div className="grid gap-3 lg:grid-cols-2">
          {patterns.questions.length > 0 ? (
            <section className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-4">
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
            <section className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-4">
              <p className="flex items-center gap-1.5 text-sm font-medium text-foreground">
                <Search className="size-4 text-primary" />
                Похожие запросы
              </p>
              <div className="mt-2.5 flex flex-wrap gap-1.5">
                {patterns.related_searches.map((search) => (
                  <span
                    key={search}
                    className="rounded-full border border-white/[0.07] bg-black/20 px-2.5 py-1 text-[11px] text-muted-foreground"
                  >
                    {search}
                  </span>
                ))}
              </div>
            </section>
          ) : null}
        </div>
      )}
    </div>
  );
}
