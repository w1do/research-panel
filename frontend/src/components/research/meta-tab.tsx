import { FileText, Lightbulb, SearchX } from "lucide-react";

import { EmptyState } from "@/components/common/empty-state";
import { Badge } from "@/components/ui/badge";
import type { CompetitorAnalysis, Recommendation } from "@/api/types";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

function LengthHint({ length, limit }: { length: number | null; limit: number }) {
  if (length === null) return null;
  const inRange = length >= limit * 0.7 && length <= limit;
  return (
    <span
      className={cn(
        "ml-1.5 text-[10px] tabular-nums",
        inRange ? "text-success" : "text-warning",
      )}
      title={inRange ? "Длина в пределах нормы" : `Рекомендуемая длина — до ${limit} символов`}
    >
      {length}
    </span>
  );
}

interface MetaTabProps {
  analyses: CompetitorAnalysis[];
  recommendation: Recommendation | null;
}

export function MetaTab({ analyses, recommendation }: MetaTabProps) {
  if (analyses.length === 0) {
    return (
      <EmptyState
        icon={SearchX}
        title="Нет данных по мета-тегам"
        description="Анализ конкурентов появится, когда будут собраны тайтлы и дескрипшены из выдачи."
      />
    );
  }

  return (
    <div className="space-y-4">
      {recommendation?.status === "success" && recommendation.title ? (
        <div className="rounded-xl border border-primary/20 bg-primary/[0.04] p-4">
          <p className="flex items-center gap-2 text-[11px] uppercase tracking-[0.14em] text-primary">
            <Lightbulb className="size-3.5" />
            Рекомендация для нашего сайта
          </p>
          <p className="mt-2 text-sm font-medium leading-snug text-foreground">
            {recommendation.title}
          </p>
          {recommendation.description ? (
            <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
              {recommendation.description}
            </p>
          ) : null}
        </div>
      ) : null}

      <div className="grid gap-3 xl:grid-cols-2">
        {analyses.map((analysis) => {
          const metaTitle = analysis.meta_title ?? analysis.title;
          const metaDescription = analysis.meta_description ?? analysis.description;
          return (
            <article
              key={analysis.domain}
              className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-4"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="truncate font-medium text-foreground">{analysis.domain}</p>
                    {analysis.position !== null ? (
                      <Badge variant="outline" className="font-normal">
                        #{analysis.position}
                      </Badge>
                    ) : null}
                    {analysis.is_registry ? (
                      <Badge variant="violet" className="font-normal">
                        Реестр
                      </Badge>
                    ) : null}
                    {analysis.in_serp ? (
                      <Badge variant="success" className="font-normal">
                        В выдаче
                      </Badge>
                    ) : null}
                  </div>
                  {analysis.url ? (
                    <p
                      className="mt-0.5 truncate font-mono text-[10px] text-muted-foreground/70"
                      title={analysis.url}
                    >
                      {analysis.url}
                    </p>
                  ) : null}
                </div>
                <div className="flex shrink-0 flex-col items-end gap-1">
                  <Badge variant="outline" className="font-normal">
                    {analysis.keywords_count} ключей
                  </Badge>
                  {analysis.traffic !== null ? (
                    <span className="text-[10px] tabular-nums text-muted-foreground/70">
                      трафик {formatNumber(analysis.traffic)}
                    </span>
                  ) : null}
                </div>
              </div>

              <dl className="mt-3 space-y-2.5">
                <div>
                  <dt className="flex items-center gap-1 text-[10px] uppercase tracking-[0.12em] text-muted-foreground/60">
                    <FileText className="size-3" />
                    Title
                    <LengthHint length={analysis.title_length} limit={60} />
                  </dt>
                  <dd className="mt-1 text-[13px] leading-snug text-foreground/90">
                    {metaTitle || "—"}
                  </dd>
                  {analysis.meta_error ? (
                    <dd className="mt-1 text-[10px] text-warning">{analysis.meta_error}</dd>
                  ) : null}
                </div>
                <div>
                  <dt className="flex items-center gap-1 text-[10px] uppercase tracking-[0.12em] text-muted-foreground/60">
                    <FileText className="size-3" />
                    Description
                    <LengthHint length={analysis.description_length} limit={160} />
                  </dt>
                  <dd className="mt-1 text-xs leading-relaxed text-muted-foreground">
                    {metaDescription || "—"}
                  </dd>
                </div>
                {analysis.h1 ? (
                  <div>
                    <dt className="text-[10px] uppercase tracking-[0.12em] text-muted-foreground/60">
                      H1
                    </dt>
                    <dd className="mt-1 text-xs leading-relaxed text-foreground/80">
                      {analysis.h1}
                    </dd>
                  </div>
                ) : null}
              </dl>

              {analysis.insight ? (
                <p className="mt-3 rounded-lg border border-white/[0.06] bg-black/20 px-2.5 py-2 text-[11px] leading-relaxed text-muted-foreground">
                  {analysis.insight}
                </p>
              ) : null}

              {analysis.title_suggestion || analysis.description_suggestion ? (
                <div className="mt-3 space-y-2 rounded-lg border border-accent/15 bg-accent/[0.04] p-2.5">
                  <p className="flex items-center gap-1.5 text-[10px] uppercase tracking-[0.12em] text-accent">
                    <Lightbulb className="size-3" />
                    Что улучшить
                  </p>
                  {analysis.title_suggestion ? (
                    <p className="text-[11px] leading-relaxed text-muted-foreground">
                      <span className="text-foreground/80">Title:</span>{" "}
                      {analysis.title_suggestion}
                    </p>
                  ) : null}
                  {analysis.description_suggestion ? (
                    <p className="text-[11px] leading-relaxed text-muted-foreground">
                      <span className="text-foreground/80">Description:</span>{" "}
                      {analysis.description_suggestion}
                    </p>
                  ) : null}
                </div>
              ) : null}
            </article>
          );
        })}
      </div>
    </div>
  );
}
