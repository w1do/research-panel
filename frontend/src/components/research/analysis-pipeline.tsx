import { BarChart3, CheckCircle2, Search, Users, Workflow } from "lucide-react";
import type { ComponentType } from "react";

import { Badge } from "@/components/ui/badge";
import type { AnalysisPipelineStage } from "@/api/types";
import { formatDuration, formatNumber, pluralRu } from "@/lib/format";
import { cn } from "@/lib/utils";

const STAGE_ORDER = ["demand", "serp", "competitors", "final"];

const STAGE_LABELS: Record<string, string> = {
  demand: "Спрос",
  serp: "Выдача",
  competitors: "Конкуренты",
  final: "Итог",
};

const STAGE_HINTS: Record<string, string> = {
  demand: "SemRush собирает максимум спроса",
  serp: "SerpAPI анализирует seed и топ-ключи",
  competitors: "Keys.so и SemRush собирают конкурентов",
  final: "Спрос, упущенное и свободный спрос",
};

const STAGE_ICONS: Record<string, ComponentType<{ className?: string }>> = {
  demand: BarChart3,
  serp: Search,
  competitors: Users,
  final: CheckCircle2,
};

const SOURCE_LABELS: Record<string, string> = {
  semrush: "SemRush",
  serpapi: "SerpAPI",
  keysso: "Keys.so",
  "keysso+semrush": "Keys.so + SemRush",
  "semrush+keysso": "SemRush + Keys.so",
  internal: "Внутренний расчёт",
};

const STATUS_LABELS: Record<string, string> = {
  success: "Успешно",
  partial: "Частично",
  empty: "Пусто",
  error: "Ошибка",
};

function statusVariant(status: string): "success" | "warning" | "secondary" | "danger" {
  if (status === "success") return "success";
  if (status === "partial") return "warning";
  if (status === "error") return "danger";
  return "secondary";
}

function sourceLabel(source: string): string {
  return SOURCE_LABELS[source] ?? source;
}

export function AnalysisPipeline({ steps }: { steps: AnalysisPipelineStage[] }) {
  if (steps.length === 0) return null;
  const ordered = [...steps].sort((left, right) => {
    const leftIndex = STAGE_ORDER.indexOf(left.name);
    const rightIndex = STAGE_ORDER.indexOf(right.name);
    return (leftIndex === -1 ? 99 : leftIndex) - (rightIndex === -1 ? 99 : rightIndex);
  });

  return (
    <section className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-4">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <p className="flex items-center gap-1.5 text-sm font-medium text-foreground">
            <Workflow className="size-4 text-primary" />
            Путь данных
          </p>
          <p className="mt-0.5 text-[11px] text-muted-foreground">
            SemRush → SerpAPI → Keys.so / SemRush → итог
          </p>
        </div>
        <span className="text-[10px] text-muted-foreground/60">
          {ordered.length} {pluralRu(ordered.length, ["этап", "этапа", "этапов"])}
        </span>
      </div>

      <div className="mt-3 grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
        {ordered.map((step, index) => {
          const Icon = STAGE_ICONS[step.name] ?? Workflow;
          return (
            <article
              key={`${step.name}-${index}`}
              className="min-w-0 rounded-lg border border-white/[0.06] bg-black/20 px-3 py-2.5"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex min-w-0 items-center gap-1.5">
                  <span className="flex size-5 shrink-0 items-center justify-center rounded-full border border-white/[0.08] bg-white/[0.03] text-[10px] tabular-nums text-muted-foreground">
                    {index + 1}
                  </span>
                  <div className="min-w-0">
                    <p className="truncate text-xs font-medium text-foreground">
                      {STAGE_LABELS[step.name] ?? step.name}
                    </p>
                    <p className="truncate text-[10px] text-muted-foreground/60">
                      {sourceLabel(step.source)}
                    </p>
                  </div>
                </div>
                <Icon className="size-3.5 shrink-0 text-primary/70" />
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                <Badge variant={statusVariant(step.status)} className="px-1.5 py-0 text-[9px] font-normal">
                  {STATUS_LABELS[step.status] ?? step.status}
                </Badge>
                <span className="text-[10px] tabular-nums text-muted-foreground">
                  {formatNumber(step.items)} · {formatDuration(step.duration_ms)}
                </span>
              </div>
              <p className="mt-1.5 text-[10px] leading-relaxed text-muted-foreground/70">
                {STAGE_HINTS[step.name] ?? "Этап сбора данных"}
              </p>
              {step.notes ? (
                <p
                  className={cn(
                    "mt-1 line-clamp-2 text-[10px] leading-relaxed text-muted-foreground",
                  )}
                  title={step.notes}
                >
                  {step.notes}
                </p>
              ) : null}
            </article>
          );
        })}
      </div>
      <p className="mt-2 text-[10px] text-muted-foreground/60">
        Ключи, приоритеты и разрывы считаются детерминированно; бриф генерирует LLM.
      </p>
    </section>
  );
}
