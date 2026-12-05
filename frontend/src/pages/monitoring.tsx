import type { ColumnDef } from "@tanstack/react-table";
import {
  Activity,
  CalendarClock,
  FolderKanban,
  Loader2,
  Play,
  RefreshCw,
  Settings2,
  SkipForward,
  Star,
} from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router";
import { toast } from "sonner";

import { ConfigRequiredNotice } from "@/components/common/config-required-notice";
import { DataTable } from "@/components/common/data-table";
import { DeltaIndicator } from "@/components/common/delta-indicator";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { ChartSkeleton, PageHeaderSkeleton } from "@/components/common/skeletons";
import { RunStatusBadge } from "@/components/common/status-badge";
import { DiffSummaryChips } from "@/components/monitoring/monitoring-diff";
import { MonitoringCharts } from "@/components/monitoring/monitoring-charts";
import { MonitoringDiffView } from "@/components/monitoring/monitoring-diff";
import { MonitoringRuns } from "@/components/monitoring/monitoring-runs";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import {
  useMonitoringDiff,
  useMonitoringOverview,
  useMonitoringSeries,
  useStartMonitoringRun,
} from "@/api/hooks/use-monitoring";
import { useToggleProjectMonitoring } from "@/api/hooks/use-projects";
import { useRuns } from "@/api/hooks/use-research";
import type { MonitoringQueryOverview, MonitoringRunSkipped, SeriesParams } from "@/api/types";
import { useProjectContext } from "@/hooks/use-project-context";
import {
  getConfigurationErrorCode,
  getErrorMessage,
  isApiErrorCode,
  type ConfigurationErrorCode,
} from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import { ROUTES } from "@/lib/routes";
import { cn } from "@/lib/utils";

type DetailLevel = "minimal" | "extended";

const PERIODS = [7, 30, 90] as const;

function QueryOverviewTable({
  queries,
  onRunQuery,
  isStarting,
  startingQueryId,
}: {
  queries: MonitoringQueryOverview[];
  onRunQuery: (queryId: number) => void;
  isStarting: boolean;
  startingQueryId: number | null;
}) {
  const columns = useMemo<ColumnDef<MonitoringQueryOverview>[]>(
    () => [
      {
        accessorKey: "text",
        header: "Запрос",
        cell: ({ row }) => (
          <span className="flex items-center gap-1.5 text-[13px] text-foreground/90">
            {row.original.is_main ? <Star className="size-3 fill-primary text-primary" /> : null}
            {row.original.text}
          </span>
        ),
      },
      {
        accessorKey: "own_position",
        header: "Наш сайт",
        cell: ({ row }) => (
          <div className="flex items-center gap-2">
            <span className="tabular-nums text-foreground">
              {row.original.own_position ?? "—"}
            </span>
            {row.original.own_position_delta !== null ? (
              <DeltaIndicator delta={row.original.own_position_delta} />
            ) : null}
          </div>
        ),
      },
      {
        accessorKey: "summary",
        header: "Сводка",
        enableSorting: false,
        cell: ({ row }) =>
          row.original.summary ? (
            <DiffSummaryChips summary={row.original.summary} compact />
          ) : (
            <span className="text-[11px] text-muted-foreground/60">Первый снимок</span>
          ),
      },
      {
        accessorKey: "last_run",
        header: "Последний прогон",
        enableSorting: false,
        cell: ({ row }) =>
          row.original.last_run ? (
            <div className="flex items-center gap-2">
              <RunStatusBadge status={row.original.last_run.status} />
              <span className="whitespace-nowrap text-[11px] text-muted-foreground">
                {formatDateTime(
                  row.original.last_run.finished_at ?? row.original.last_run.started_at,
                )}
              </span>
            </div>
          ) : (
            <span className="text-[11px] text-muted-foreground/60">Нет прогонов</span>
          ),
      },
      {
        id: "actions",
        header: "",
        enableSorting: false,
        cell: ({ row }) => (
          <div className="flex justify-end">
            <Button
              variant="ghost"
              size="icon"
              className="size-8 text-muted-foreground/60 hover:text-primary"
              onClick={() => onRunQuery(row.original.query_id)}
              disabled={isStarting}
              aria-label={`Запустить мониторинг: ${row.original.text}`}
              title="Запустить по этому запросу"
            >
              {startingQueryId === row.original.query_id ? (
                <Loader2 className="size-3.5 animate-spin" />
              ) : (
                <Play className="size-3.5" />
              )}
            </Button>
          </div>
        ),
      },
    ],
    [isStarting, startingQueryId, onRunQuery],
  );

  return (
    <DataTable
      columns={columns}
      data={queries}
      emptyMessage="В проекте нет ключевых запросов."
    />
  );
}

export function MonitoringPage() {
  const { project, projectId, isLoading, error, refetch } = useProjectContext();
  const overviewQuery = useMonitoringOverview(projectId);
  const runsQuery = useRuns(projectId, "monitoring");
  const runs = runsQuery.data ?? [];
  const [selectedRunId, setSelectedRunId] = useState<number | null>(null);
  const [detail, setDetail] = useState<DetailLevel>("minimal");
  const [days, setDays] = useState<number>(30);
  const [queryId, setQueryId] = useState<number | null>(null);
  const [configError, setConfigError] = useState<ConfigurationErrorCode | null>(null);
  const [skipped, setSkipped] = useState<MonitoringRunSkipped[]>([]);
  const [startingQueryId, setStartingQueryId] = useState<number | null>(null);
  const toggleMonitoring = useToggleProjectMonitoring();
  const startMonitoring = useStartMonitoringRun(projectId ?? 0);

  const overview = overviewQuery.data;
  const overviewQueries = overview?.queries ?? [];

  const activeRunId =
    selectedRunId !== null && runs.some((run) => run.id === selectedRunId)
      ? selectedRunId
      : (runs[0]?.id ?? null);
  const diffQuery = useMonitoringDiff(projectId, activeRunId);

  const seriesParams: SeriesParams = {
    days,
    queryId,
    limitDomains: 10,
    kind: "monitoring",
  };
  const seriesQuery = useMonitoringSeries(projectId, seriesParams);

  const handleToggle = (enabled: boolean) => {
    if (!project) return;
    toggleMonitoring.mutate(
      { projectId: project.id, enabled },
      {
        onSuccess: () =>
          toast.success(enabled ? "Мониторинг включён" : "Мониторинг выключен", {
            description: "Ночные снимки выполняются в 00:00.",
          }),
        onError: (mutationError) => toast.error(getErrorMessage(mutationError)),
      },
    );
  };

  const handleRunNow = async (queryIds?: number[]) => {
    if (!projectId) return;
    setConfigError(null);
    setSkipped([]);
    setStartingQueryId(queryIds?.length === 1 ? (queryIds[0] ?? null) : null);
    try {
      const result = await startMonitoring.mutateAsync({
        query_ids: queryIds ?? null,
        force_refresh: false,
      });
      setSkipped(result.skipped);
      if (result.runs.length > 0) {
        setSelectedRunId(result.runs[result.runs.length - 1]?.id ?? null);
        toast.success(
          `Запущено прогонов: ${result.runs.length}`,
          result.skipped.length > 0
            ? { description: `Пропущено: ${result.skipped.length}` }
            : undefined,
        );
      } else if (result.skipped.length > 0) {
        toast.info("Прогоны уже выполняются");
      } else {
        toast.info("Нет запросов для запуска");
      }
    } catch (mutationError) {
      const code = getConfigurationErrorCode(mutationError);
      if (code) {
        setConfigError(code);
        return;
      }
      if (isApiErrorCode(mutationError, "run_in_progress")) return;
      toast.error(getErrorMessage(mutationError));
    } finally {
      setStartingQueryId(null);
    }
  };

  if (isLoading) {
    return (
      <div className="space-y-6">
        <PageHeaderSkeleton />
        <ChartSkeleton />
        <div className="grid gap-5 xl:grid-cols-[300px_minmax(0,1fr)]">
          <Skeleton className="h-72 w-full rounded-2xl" />
          <Skeleton className="h-96 w-full rounded-2xl" />
        </div>
      </div>
    );
  }

  if (error) {
    return <ErrorState error={error} onRetry={refetch} />;
  }

  if (!project) {
    return (
      <EmptyState
        icon={FolderKanban}
        title="Нет проекта для мониторинга"
        description="Создайте проект в Workspace и включите ежедневный мониторинг."
        action={
          <Button asChild>
            <Link to={ROUTES.workspace}>Перейти в Workspace</Link>
          </Button>
        }
      />
    );
  }

  if (overviewQuery.error) {
    return (
      <ErrorState
        error={overviewQuery.error}
        onRetry={() => void overviewQuery.refetch()}
      />
    );
  }

  const enabled = overview?.enabled ?? project.monitoring_enabled;
  const timezone = overview?.timezone ?? "Europe/Moscow";
  const series = seriesQuery.data;

  return (
    <div className="space-y-6">
      <header className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <p className="eyebrow">Мониторинг · {project.name}</p>
          <h2 className="page-title mt-1.5">Динамика позиций</h2>
          <p className="mt-2 max-w-xl text-sm leading-relaxed text-muted-foreground">
            Ежедневные снимки выдачи и семантики. Позиции, состав ТОПа, мета-теги
            и ключи сравниваются с предыдущим прогоном.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Button
            variant="secondary"
            onClick={() => void handleRunNow()}
            disabled={startMonitoring.isPending}
          >
            {startMonitoring.isPending ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <Play />
            )}
            Запустить сейчас
          </Button>
          <Button asChild variant="ghost" size="sm">
            <Link to={ROUTES.settings}>
              <Settings2 />
              Хранение
            </Link>
          </Button>
        </div>
      </header>

      {configError ? <ConfigRequiredNotice code={configError} projectId={projectId} /> : null}

      {skipped.length > 0 ? (
        <div className="rounded-xl border border-warning/20 bg-warning/[0.05] px-4 py-3 text-xs text-warning">
          <p className="flex items-center gap-1.5 font-medium">
            <SkipForward className="size-3.5" />
            Пропущено запросов: {skipped.length}
          </p>
          <ul className="mt-1.5 space-y-1 text-[11px] text-muted-foreground">
            {skipped.map((item) => (
              <li key={item.query_id}>
                {overviewQueries.find((query) => query.query_id === item.query_id)?.text ??
                  `Запрос #${item.query_id}`}{" "}
                — уже идёт
                {item.run_id ? ` (прогон #${item.run_id})` : ""}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <section className="glass-panel flex flex-col gap-4 p-5 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-center gap-4">
          <div className="flex size-10 shrink-0 items-center justify-center rounded-xl border border-white/[0.08] bg-white/[0.03]">
            <CalendarClock className="size-4 text-primary" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <p className="text-sm font-medium text-foreground">
                Ежедневный мониторинг в 00:00 ({timezone})
              </p>
              <Switch
                checked={enabled}
                onCheckedChange={handleToggle}
                disabled={toggleMonitoring.isPending || overviewQuery.isLoading}
                aria-label="Ежедневный мониторинг"
              />
            </div>
            <p className="mt-1 text-[11px] text-muted-foreground">
              Следующий запуск: {formatDateTime(overview?.next_run_at, timezone)} · последний:{" "}
              {formatDateTime(overview?.last_run_at, timezone)}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
          <Badge variant={enabled ? "success" : "secondary"}>
            {enabled ? "Включён" : "Выключен"}
          </Badge>
          <span>Запросов: {overviewQueries.length}</span>
        </div>
      </section>

      <section className="glass-panel overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.06] px-5 py-4">
          <div>
            <h3 className="font-display text-sm font-semibold text-foreground">Запросы проекта</h3>
            <p className="mt-0.5 text-xs text-muted-foreground">
              Позиция нашего сайта, дельта к предыдущему снимку и сводка изменений.
            </p>
          </div>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => void handleRunNow()}
            disabled={startMonitoring.isPending || overviewQueries.length === 0}
          >
            <RefreshCw className="size-3.5" />
            Обновить все
          </Button>
        </div>
        <div className="p-2">
          {overviewQuery.isLoading ? (
            <div className="space-y-2 p-3">
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-10 w-full" />
            </div>
          ) : (
            <QueryOverviewTable
              queries={overviewQueries}
              onRunQuery={(id) => void handleRunNow([id])}
              isStarting={startMonitoring.isPending}
              startingQueryId={startingQueryId}
            />
          )}
        </div>
      </section>

      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="font-display text-sm font-semibold text-foreground">Графики</h3>
            <Badge variant="outline" className="font-normal">
              {days} дней
            </Badge>
            {series?.own_domain ? (
              <Badge variant="default" className="gap-1 font-normal">
                <Activity className="size-3" />
                наш домен: {series.own_domain}
              </Badge>
            ) : null}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-lg border border-white/[0.08] bg-black/20 p-0.5">
              {PERIODS.map((period) => (
                <button
                  key={period}
                  type="button"
                  onClick={() => setDays(period)}
                  className={cn(
                    "rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors",
                    days === period
                      ? "bg-white/[0.08] text-foreground"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {period} дн.
                </button>
              ))}
            </div>
            <Select
              value={queryId ? String(queryId) : "all"}
              onValueChange={(value) => setQueryId(value === "all" ? null : Number(value))}
            >
              <SelectTrigger className="h-9 w-56" aria-label="Фильтр по запросу">
                <SelectValue placeholder="Все запросы" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">Все запросы</SelectItem>
                {overviewQueries.map((query) => (
                  <SelectItem key={query.query_id} value={String(query.query_id)}>
                    {query.text}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <div className="inline-flex rounded-lg border border-white/[0.08] bg-black/20 p-0.5">
              {(
                [
                  { value: "minimal", label: "Минимально" },
                  { value: "extended", label: "Расширенно" },
                ] as const
              ).map((option) => (
                <button
                  key={option.value}
                  type="button"
                  onClick={() => setDetail(option.value)}
                  className={cn(
                    "rounded-md px-3 py-1.5 text-xs font-medium transition-colors",
                    detail === option.value
                      ? "bg-white/[0.08] text-foreground"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {option.label}
                </button>
              ))}
            </div>
          </div>
        </div>

        {seriesQuery.isLoading ? (
          <div className="grid gap-4 xl:grid-cols-3">
            <ChartSkeleton className="xl:col-span-2" />
            <ChartSkeleton />
            <ChartSkeleton className="xl:col-span-3" />
          </div>
        ) : seriesQuery.error ? (
          <ErrorState error={seriesQuery.error} onRetry={() => void seriesQuery.refetch()} />
        ) : series ? (
          <MonitoringCharts series={series} />
        ) : null}
      </section>

      <div className="grid items-start gap-5 xl:grid-cols-[300px_minmax(0,1fr)]">
        <MonitoringRuns runs={runs} selectedRunId={activeRunId} onSelect={setSelectedRunId} />

        <section className="glass-panel min-h-[360px] p-5 sm:p-6">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-white/[0.06] pb-3">
            <div>
              <h3 className="font-display text-sm font-semibold text-foreground">
                Детали снимка
              </h3>
              <p className="mt-0.5 text-[11px] text-muted-foreground">
                Изменения относительно предыдущего прогона
              </p>
            </div>
            {activeRunId ? (
              <span className="text-[11px] tabular-nums text-muted-foreground/60">
                #{activeRunId}
              </span>
            ) : null}
          </div>

          {runsQuery.isLoading || (diffQuery.isLoading && activeRunId !== null) ? (
            <div className="space-y-3">
              <Skeleton className="h-8 w-48" />
              <Skeleton className="h-32 w-full" />
              <Skeleton className="h-48 w-full" />
            </div>
          ) : activeRunId === null ? (
            <EmptyState
              icon={Activity}
              title="Нет снимков"
              description={
                enabled
                  ? "Первый снимок появится после ближайшего ночного прогона или ручного запуска."
                  : "Включите мониторинг, чтобы панель начала собирать снимки каждый день."
              }
            />
          ) : diffQuery.data ? (
            <MonitoringDiffView diff={diffQuery.data} detail={detail} />
          ) : isApiErrorCode(diffQuery.error, "snapshot_not_found") ? (
            <EmptyState
              icon={Activity}
              title="Снимок недоступен"
              description="Снимок недоступен: удалён политикой хранения или прогон не завершён."
            />
          ) : diffQuery.error ? (
            <ErrorState error={diffQuery.error} onRetry={() => void diffQuery.refetch()} />
          ) : (
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="size-4 animate-spin" />
              Сравниваем снимки…
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
