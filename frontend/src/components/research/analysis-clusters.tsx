import {
  AlertTriangle,
  ChevronDown,
  ClipboardCopy,
  ExternalLink,
  FileText,
  Layers,
} from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { EmptyState } from "@/components/common/empty-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { AnalysisCluster } from "@/api/types";
import { formatNumber, formatPercent } from "@/lib/format";
import { cn } from "@/lib/utils";

import {
  formatPriorityScore,
  INTENT_LABELS,
  INTENT_VARIANTS,
  PAGE_TYPE_LABELS,
  PAGE_TYPE_VARIANTS,
  PRIORITY_LABELS,
  PRIORITY_VARIANTS,
  priorityFromScore,
} from "./analysis-labels";

interface AnalysisClustersProps {
  clusters: AnalysisCluster[];
  onGenerateBrief?: (cluster: AnalysisCluster) => void;
  focusClusterId?: string | null;
  focusClusterToken?: number;
}

export function AnalysisClusters({
  clusters,
  onGenerateBrief,
  focusClusterId,
  focusClusterToken,
}: AnalysisClustersProps) {
  const [expanded, setExpanded] = useState<Set<string>>(new Set());

  useEffect(() => {
    if (!focusClusterId) return;
    setExpanded((current) => {
      if (current.has(focusClusterId)) return current;
      const next = new Set(current);
      next.add(focusClusterId);
      return next;
    });
  }, [focusClusterId, focusClusterToken]);

  const toggle = (id: string) => {
    setExpanded((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const copyKeywords = async (cluster: AnalysisCluster) => {
    try {
      await navigator.clipboard.writeText(cluster.keywords.map((item) => item.keyword).join("\n"));
      toast.success("Ключи скопированы", { description: cluster.name });
    } catch {
      toast.error("Не удалось скопировать ключи");
    }
  };

  if (clusters.length === 0) {
    return (
      <EmptyState
        icon={Layers}
        title="Кластеры не сформированы"
        description="Для кластеризации нужно несколько ключей с общим интентом и темой."
        compact
      />
    );
  }

  return (
    <div className="grid gap-3 xl:grid-cols-2">
      {clusters.map((cluster) => {
        const isOpen = expanded.has(cluster.id);
        const priority = priorityFromScore(cluster.avg_priority);
        return (
          <article
            key={cluster.id}
            id={`cluster-${cluster.id}`}
            className={cn(
              "rounded-xl border bg-surface-2 transition-colors hover:border-border",
              focusClusterId === cluster.id
                ? "border-strong bg-surface-3"
                : "border-border",
            )}
          >
            <button
              type="button"
              onClick={() => toggle(cluster.id)}
              aria-expanded={isOpen}
              className="w-full px-4 py-3.5 text-left"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="truncate font-display text-sm font-semibold text-foreground">
                    {cluster.name}
                  </p>
                  <p className="mt-0.5 truncate text-[11px] text-muted-foreground">
                    Главный ключ: {cluster.main_keyword}
                  </p>
                </div>
                <ChevronDown
                  className={cn(
                    "mt-0.5 size-4 shrink-0 text-muted-foreground transition-transform",
                    isOpen && "rotate-180",
                  )}
                />
              </div>
              <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
                <Badge variant={PAGE_TYPE_VARIANTS[cluster.page_type]} className="font-normal">
                  {PAGE_TYPE_LABELS[cluster.page_type]}
                </Badge>
                <Badge variant={INTENT_VARIANTS[cluster.dominant_intent]} className="font-normal">
                  {INTENT_LABELS[cluster.dominant_intent]}
                </Badge>
                <Badge variant={PRIORITY_VARIANTS[priority]} className="font-normal">
                  {PRIORITY_LABELS[priority]} · {formatPriorityScore(cluster.avg_priority)}
                </Badge>
                {cluster.target_pages && cluster.target_pages.length > 0 ? (
                  <Badge variant="outline" className="font-normal">
                    страниц: {cluster.target_pages.length}
                  </Badge>
                ) : null}
                {cluster.cannibalization && cluster.cannibalization.length > 0 ? (
                  <Badge variant="warning" className="font-normal">
                    каннибализация
                  </Badge>
                ) : null}
              </div>
              <div className="mt-2.5 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-muted-foreground">
                <span>{cluster.keywords.length} ключей</span>
                <span>объём {formatNumber(cluster.total_volume)}</span>
                <span>{cluster.competitors_covering.length} конкурентов</span>
              </div>
            </button>

            {isOpen ? (
              <div className="space-y-3 border-t border-border px-4 py-3">
                <div className="max-h-52 space-y-1 overflow-y-auto rounded-lg border border-border bg-control p-1.5">
                  {cluster.keywords.map((item) => (
                    <div
                      key={item.keyword}
                      className="flex items-center justify-between gap-3 rounded px-2 py-1 text-[11px] hover:bg-surface-3"
                    >
                      <span className="truncate text-foreground">{item.keyword}</span>
                      <span className="flex shrink-0 items-center gap-2 text-muted-foreground">
                        {item.is_long_tail ? (
                          <Badge variant="outline" className="px-1 py-0 text-[9px] font-normal">
                            long tail
                          </Badge>
                        ) : null}
                        <span className="tabular-nums">
                          {item.volume === null ? "—" : formatNumber(item.volume)}
                        </span>
                      </span>
                    </div>
                  ))}
                </div>

                {cluster.long_tail_keywords.length > 0 ? (
                  <div>
                    <p className="text-[10px] text-subtle">
                      Длинный хвост
                    </p>
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      {cluster.long_tail_keywords.map((keyword) => (
                        <span
                          key={keyword}
                          className="rounded-full border border-border bg-surface-2 px-2 py-0.5 text-[10px] text-muted-foreground"
                        >
                          {keyword}
                        </span>
                      ))}
                    </div>
                  </div>
                ) : null}

                {cluster.competitors_covering.length > 0 ? (
                  <div>
                    <p className="text-[10px] text-subtle">
                      Покрывают
                    </p>
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      {cluster.competitors_covering.map((domain) => (
                        <span
                          key={domain}
                          className="rounded-full border border-border bg-surface-2 px-2 py-0.5 text-[10px] text-muted-foreground"
                        >
                          {domain}
                        </span>
                      ))}
                    </div>
                  </div>
                ) : null}

                {cluster.target_pages && cluster.target_pages.length > 0 ? (
                  <div>
                    <p className="text-[10px] text-subtle">
                      Целевые страницы
                    </p>
                    <div className="mt-1.5 space-y-1.5">
                      {cluster.target_pages.map((page) => (
                        <div
                          key={page.url}
                          className="rounded-lg border border-border bg-control px-2.5 py-2"
                        >
                          <a
                            href={page.url}
                            target="_blank"
                            rel="noreferrer noopener"
                            className="inline-flex max-w-full items-center gap-1 truncate font-mono text-[10px] text-primary hover:underline"
                            title={page.url}
                          >
                            <span className="truncate">{page.url}</span>
                            <ExternalLink className="size-3 shrink-0" aria-hidden />
                          </a>
                          <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-[10px] text-muted-foreground">
                            {page.organic_traffic !== null ? (
                              <span>трафик {formatNumber(page.organic_traffic)}</span>
                            ) : null}
                            {page.traffic_percent !== null ? (
                              <span>доля {formatPercent(page.traffic_percent)}</span>
                            ) : null}
                            {Object.entries(page.intent_breakdown).map(([intent, count]) => (
                              <span key={intent}>
                                {intent}: {count}
                              </span>
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                ) : null}

                {cluster.cannibalization && cluster.cannibalization.length > 0 ? (
                  <div className="rounded-lg border border-warning/25 bg-warning/[0.05] px-2.5 py-2">
                    <p className="flex items-center gap-1.5 text-[10px] text-warning">
                      <AlertTriangle className="size-3" aria-hidden />
                      Возможная каннибализация
                    </p>
                    <div className="mt-1.5 space-y-1.5">
                      {cluster.cannibalization.map((item) => (
                        <div key={item.url}>
                          <a
                            href={item.url}
                            target="_blank"
                            rel="noreferrer noopener"
                            className="inline-flex max-w-full items-center gap-1 truncate font-mono text-[10px] text-primary hover:underline"
                            title={item.url}
                          >
                            <span className="truncate">{item.url}</span>
                            <ExternalLink className="size-3 shrink-0" aria-hidden />
                          </a>
                          {item.keywords.length > 0 ? (
                            <div className="mt-1 flex flex-wrap gap-1">
                              {item.keywords.map((keyword) => (
                                <span
                                  key={keyword}
                                  className="rounded-full border border-border bg-surface-2 px-2 py-0.5 text-[10px] text-muted-foreground"
                                >
                                  {keyword}
                                </span>
                              ))}
                            </div>
                          ) : null}
                        </div>
                      ))}
                    </div>
                  </div>
                ) : null}

                <div className="flex flex-wrap gap-2 pt-1">
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    onClick={() => void copyKeywords(cluster)}
                  >
                    <ClipboardCopy />
                    Скопировать ключи
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => onGenerateBrief?.(cluster)}
                    disabled={!onGenerateBrief}
                    title={
                      onGenerateBrief
                        ? "Сгенерировать бриф по кластеру"
                        : "Бриф появится на следующем этапе"
                    }
                  >
                    <FileText />
                    Бриф по кластеру
                  </Button>
                  {!onGenerateBrief ? (
                    <span className="self-center text-[10px] text-subtle">
                      Бриф появится на следующем этапе
                    </span>
                  ) : null}
                </div>
              </div>
            ) : null}
          </article>
        );
      })}
    </div>
  );
}
