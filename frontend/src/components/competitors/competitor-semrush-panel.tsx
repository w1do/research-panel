import { Globe2, Loader2, RefreshCw, X } from "lucide-react";

import { DomainHistoryChart } from "@/components/common/domain-history-chart";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useDomainBacklinks, useDomainOverview } from "@/api/hooks/use-semrush";
import type { DomainBacklinks, DomainMetric } from "@/api/types";
import { formatDateTime, formatNumber } from "@/lib/format";
import { semrushSourceLabel } from "@/lib/semrush";

interface CompetitorSemrushPanelProps {
  projectId: number | null;
  domain: string;
  onClose?: () => void;
}

function MetricTile({
  label,
  value,
  tone,
}: {
  label: string;
  value: number | null | undefined;
  tone?: string;
}) {
  return (
    <div className="rounded-xl border border-border bg-control px-3 py-2.5">
      <p className="text-[10px] text-subtle">{label}</p>
      <p className={`mt-1 text-[18px] font-medium leading-none tracking-[-0.02em] tabular-nums ${tone ?? "text-foreground"}`}>
        {value === null || value === undefined ? "—" : formatNumber(value)}
      </p>
    </div>
  );
}

function OverviewMetrics({ latest }: { latest: DomainMetric }) {
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-5">
      <MetricTile label="Рейтинг" value={latest.rank} />
      <MetricTile label="Органические позиции" value={latest.organic_positions} />
      <MetricTile label="Органический трафик" value={latest.organic_traffic} />
      <MetricTile label="Позиции 1–3" value={latest.positions_top3} tone="text-green" />
      <MetricTile label="Позиции 4–10" value={latest.positions_top4_10} tone="text-blue" />
      <MetricTile label="Позиции 11–20" value={latest.positions_top11_20} tone="text-orange" />
      <MetricTile label="Новые ключи" value={latest.new_keywords} tone="text-green" />
      <MetricTile label="Потерянные ключи" value={latest.lost_keywords} tone="text-red" />
      <MetricTile label="Брендовый трафик" value={latest.branded_traffic} />
    </div>
  );
}

function BacklinksMetrics({ data }: { data: DomainBacklinks }) {
  const empty =
    data.score === null &&
    data.backlinks_count === null &&
    data.domains_count === null &&
    data.follows === null &&
    data.nofollows === null &&
    data.new_backlinks === null &&
    data.lost_backlinks === null;
  if (empty) {
    return (
      <EmptyState
        icon={Globe2}
        title="Бэклинков нет"
        description="SemRush не вернул данных по обратным ссылкам домена."
        compact
      />
    );
  }
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-7">
      <MetricTile label="Авторитет" value={data.score === null ? null : Math.round(data.score)} />
      <MetricTile label="Обратные ссылки" value={data.backlinks_count} />
      <MetricTile label="Домены-источники" value={data.domains_count} />
      <MetricTile label="Follow" value={data.follows} tone="text-green" />
      <MetricTile label="Nofollow" value={data.nofollows} />
      <MetricTile label="Новые ссылки" value={data.new_backlinks} tone="text-green" />
      <MetricTile label="Потерянные ссылки" value={data.lost_backlinks} tone="text-red" />
    </div>
  );
}

function SourceLine({
  fetchedAt,
  source,
  warnings,
}: {
  fetchedAt: string | null;
  source: string;
  warnings: string[];
}) {
  return (
    <div className="space-y-1 text-[11px] text-muted-foreground">
      <p>
        По данным {semrushSourceLabel(source)} от {formatDateTime(fetchedAt)}
      </p>
      {warnings.length > 0 ? (
        <ul className="space-y-1">
          {warnings.map((warning) => (
            <li key={warning} className="text-warning">
              {warning}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

export function CompetitorSemrushPanel({
  projectId,
  domain,
  onClose,
}: CompetitorSemrushPanelProps) {
  const overview = useDomainOverview(projectId, domain, 12);
  const backlinks = useDomainBacklinks(projectId, domain);
  const isBusy = overview.isLoading || backlinks.isLoading || overview.isRefreshing || backlinks.isRefreshing;

  const refreshAll = () => {
    overview.refresh();
    backlinks.refresh();
  };

  return (
    <section className="panel overflow-hidden" aria-labelledby={`semrush-domain-${domain}`}>
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border px-5 py-4">
        <div className="flex min-w-0 items-start gap-3">
          <div className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-border bg-surface-2">
            <Globe2 className="size-4 text-subtle" strokeWidth={1.75} aria-hidden />
          </div>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h3
                id={`semrush-domain-${domain}`}
                className="font-display text-sm font-semibold text-foreground"
              >
                SemRush: {domain}
              </h3>
              <Badge variant="outline" className="font-normal">
                обзор домена
              </Badge>
            </div>
            <p className="mt-0.5 text-xs text-muted-foreground">
              Органические позиции, трафик, история и обратные ссылки.
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            size="sm"
            variant="secondary"
            onClick={refreshAll}
            disabled={isBusy}
            aria-label={`Обновить SemRush для ${domain}`}
          >
            {overview.isRefreshing || backlinks.isRefreshing ? (
              <Loader2 className="size-3.5 animate-spin" />
            ) : (
              <RefreshCw className="size-3.5" />
            )}
            Обновить
          </Button>
          {onClose ? (
            <Button
              type="button"
              size="icon"
              variant="ghost"
              className="size-9 text-subtle"
              onClick={onClose}
              aria-label="Закрыть обзор домена"
            >
              <X />
            </Button>
          ) : null}
        </div>
      </div>

      <div className="space-y-5 p-5">
        <div role="status" aria-live="polite" className="text-[11px] text-muted-foreground">
          {isBusy ? "Загружаем данные SemRush…" : null}
        </div>

        {overview.error ? (
          <ErrorState
            error={overview.error}
            onRetry={() => void overview.refetch()}
            compact
          />
        ) : overview.isLoading ? (
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-5">
            {Array.from({ length: 9 }).map((_, index) => (
              <Skeleton key={index} className="h-16 w-full rounded-xl" />
            ))}
          </div>
        ) : overview.data ? (
          <div className="space-y-4">
            {overview.data.latest ? (
              <>
                <OverviewMetrics latest={overview.data.latest} />
                <SourceLine
                  fetchedAt={overview.data.fetched_at}
                  source={overview.data.source}
                  warnings={overview.data.warnings}
                />
                <div className="rounded-xl border border-border bg-surface-2 p-4">
                  <p className="text-sm font-medium text-foreground">История обзора домена</p>
                  <div className="mt-3">
                    <DomainHistoryChart history={overview.data.history} />
                  </div>
                </div>
              </>
            ) : (
              <EmptyState
                icon={Globe2}
                title="Нет данных SemRush по домену"
                description="Провайдер не вернул месячных метрик для этого домена."
                compact
              />
            )}
          </div>
        ) : null}

        <section className="space-y-3 border-t border-border pt-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm font-medium text-foreground">Обратные ссылки</p>
            {backlinks.data ? (
              <span className="text-[11px] text-muted-foreground">
                {semrushSourceLabel(backlinks.data.source)} от {formatDateTime(backlinks.data.fetched_at)}
              </span>
            ) : null}
          </div>
          {backlinks.error ? (
            <ErrorState
              error={backlinks.error}
              onRetry={() => void backlinks.refetch()}
              compact
            />
          ) : backlinks.isLoading ? (
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-7">
              {Array.from({ length: 7 }).map((_, index) => (
                <Skeleton key={index} className="h-16 w-full rounded-xl" />
              ))}
            </div>
          ) : backlinks.data ? (
            <div className="space-y-3">
              <BacklinksMetrics data={backlinks.data} />
              {backlinks.data.warnings.length > 0 ? (
                <ul className="space-y-1 text-[11px] text-warning">
                  {backlinks.data.warnings.map((warning) => (
                    <li key={warning}>{warning}</li>
                  ))}
                </ul>
              ) : null}
            </div>
          ) : null}
        </section>
      </div>
    </section>
  );
}
