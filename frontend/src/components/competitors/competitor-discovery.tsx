import type { ColumnDef } from "@tanstack/react-table";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  KeyRound,
  Loader2,
  Radar,
  RefreshCw,
  Sparkles,
  X,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router";
import { toast } from "sonner";

import { DataTable } from "@/components/common/data-table";
import { ErrorState } from "@/components/common/error-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import {
  useAcceptCandidates,
  useDiscovery,
  useLatestDiscovery,
  useRecalibrateDiscovery,
  useRejectCandidates,
  useStartDiscovery,
} from "@/api/hooks/use-competitors";
import { useModules } from "@/api/hooks/use-modules";
import { useProjects } from "@/api/hooks/use-projects";
import type {
  CompetitorCandidate,
  CompetitorDiscoveryDetail,
  CompetitorDiscoveryStartPayload,
  DiscoveryKeywordStats,
  DiscoveryMode,
  DiscoverySourceStatus,
  KeyQuery,
} from "@/api/types";
import {
  getDiscoveryInProgressId,
  getErrorMessage,
  isApiErrorCode,
} from "@/lib/errors";
import { formatDateTime, formatNumber } from "@/lib/format";
import { queryKeys } from "@/api/query-keys";
import { COMPETITOR_LIMITS, QUERY_LIMITS } from "@/lib/constants";
import { ROUTES, routeTo } from "@/lib/routes";

const SOURCE_LABELS: Record<string, string> = {
  serp: "SERP",
  keysso: "Keys.so",
  semrush: "SemRush",
};

const DISCOVERY_STATUS_LABELS: Record<string, string> = {
  pending: "В очереди",
  running: "Идёт поиск",
  success: "Готово",
  partial: "Частично",
  error: "Ошибка",
};

const DISCOVERY_MODE_LABELS: Record<DiscoveryMode, string> = {
  semrush: "SemRush по запросу",
  combined: "Все источники",
};

const DISCOVERY_MODE_OPTIONS: ReadonlyArray<{ value: DiscoveryMode; label: string }> = [
  { value: "semrush", label: DISCOVERY_MODE_LABELS.semrush },
  { value: "combined", label: DISCOVERY_MODE_LABELS.combined },
];

const SOURCE_STATUS_LABELS: Record<string, string> = {
  success: "Успешно",
  empty: "Пусто",
  error: "Ошибка",
  disabled: "Отключён",
  skipped: "Пропущено",
};

const SOURCE_NAME_LABELS: Record<string, string> = {
  serpapi: "SerpAPI",
  keysso: "Keys.so",
  semrush: "SemRush",
  semrush_query: "SemRush по запросу",
  keywords: "Ключи конкурентов",
};

function statusVariant(status: string): "success" | "warning" | "danger" | "secondary" {
  if (status === "success") return "success";
  if (status === "partial" || status === "running" || status === "pending") return "warning";
  if (status === "error") return "danger";
  return "secondary";
}

function scoreLabel(score: number | null): string {
  return score === null ? "—" : `${Math.round(score * 100)}%`;
}

function keywordKey(value: string): string {
  return value.trim().split(/\s+/).join(" ").toLowerCase();
}

function DiscoverySourceStatusRow({
  name,
  status,
}: {
  name: string;
  status: DiscoverySourceStatus;
}) {
  const label = SOURCE_STATUS_LABELS[status.status] ?? status.status;
  return (
    <div className="rounded-lg border border-border bg-control px-3 py-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs font-medium text-foreground">
          {SOURCE_NAME_LABELS[name] ?? name}
        </span>
        <Badge variant={statusVariant(status.status)} className="px-1.5 py-0 text-[9px] font-normal">
          {label}
        </Badge>
      </div>
      <p className="mt-1 text-[10px] tabular-nums text-muted-foreground">
        {typeof status.items === "number" ? `${formatNumber(status.items)} элементов` : "—"}
      </p>
      {status.error ? (
        <p className="mt-1 line-clamp-2 text-[10px] leading-relaxed text-destructive/90" title={status.error}>
          {status.error}
        </p>
      ) : null}
    </div>
  );
}

function KeywordStatsBlock({
  stats,
  queries,
}: {
  stats: DiscoveryKeywordStats;
  queries: KeyQuery[];
}) {
  const storedItems = stats.added_items ?? [];
  const currentKeys = new Set(queries.map((query) => keywordKey(query.text)));
  const addedItems = storedItems.filter((item) => currentKeys.has(keywordKey(item)));
  const historicalAdded =
    typeof stats.added === "number" ? stats.added : storedItems.length;
  const added = storedItems.length > 0 ? addedItems.length : historicalAdded;
  const remaining = Math.max(0, QUERY_LIMITS.max - queries.length);
  const status = stats.status ?? "";
  const label = status === "disabled" ? "Не запрашивались" : SOURCE_STATUS_LABELS[status] ?? status;
  const disabled = status === "disabled";
  const allRemoved =
    storedItems.length > 0 && historicalAdded > 0 && addedItems.length === 0;
  return (
    <div className="rounded-xl border border-border bg-surface-2 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <KeyRound className="size-3.5 text-blue" strokeWidth={1.75} aria-hidden />
          <p className="text-xs font-medium text-foreground">Добавленные ключевые слова</p>
        </div>
        {status ? (
          <Badge variant={statusVariant(status)} className="px-1.5 py-0 text-[9px] font-normal">
            {label}
          </Badge>
        ) : null}
      </div>
      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-muted-foreground">
        <span>Добавлено: {formatNumber(added)}</span>
        {historicalAdded > added ? (
          <span>из {formatNumber(historicalAdded)} добавленных</span>
        ) : null}
        {typeof stats.duplicates === "number" ? (
          <span>Дубли: {formatNumber(stats.duplicates)}</span>
        ) : null}
        <span>
          Осталось до лимита {QUERY_LIMITS.max}: {formatNumber(remaining)}
        </span>
        {typeof stats.skipped_limit === "number" && stats.skipped_limit > 0 ? (
          <span>Пропущено по лимиту: {formatNumber(stats.skipped_limit)}</span>
        ) : null}
        {typeof stats.skipped_invalid === "number" && stats.skipped_invalid > 0 ? (
          <span>Некорректных: {formatNumber(stats.skipped_invalid)}</span>
        ) : null}
      </div>
      {disabled && stats.reason === "not_requested" ? (
        <p className="mt-2 text-[11px] text-muted-foreground">
          Ключи не добавлялись: переключатель был выключен.
        </p>
      ) : null}
      {remaining === 0 ? (
        <p className="mt-2 text-[11px] text-warning">
          Лимит запросов проекта {QUERY_LIMITS.max} достигнут.
        </p>
      ) : null}
      {addedItems.length > 0 ? (
        <div className="mt-2">
          <p className="text-[10px] text-subtle">Ключи в запросах проекта</p>
          <ul className="mt-1.5 flex max-h-32 flex-wrap gap-1 overflow-y-auto pr-1">
            {addedItems.map((item) => (
              <li
                key={item}
                className="rounded-full border border-border bg-control px-2 py-0.5 text-[10px] text-foreground"
              >
                {item}
              </li>
            ))}
          </ul>
        </div>
      ) : allRemoved ? (
        <p className="mt-2 rounded-lg border border-border bg-control px-2.5 py-2 text-[11px] text-muted-foreground">
          Ключи этого запуска удалены из проекта.
        </p>
      ) : !disabled && added === 0 ? (
        <p className="mt-2 text-[11px] text-muted-foreground">Новых ключей нет.</p>
      ) : null}
      {stats.error ? (
        <p className="mt-2 text-[11px] leading-relaxed text-destructive/90">{stats.error}</p>
      ) : null}
    </div>
  );
}

function AutoAddedList({ candidates }: { candidates: CompetitorCandidate[] }) {
  if (candidates.length === 0) return null;
  return (
    <div>
      <p className="flex items-center gap-1.5 text-[11px] text-success">
        <Sparkles className="size-3" />
        Добавлены автоматически: {candidates.length}
      </p>
      <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
        {candidates.map((candidate) => (
          <div
            key={candidate.id}
            className="rounded-lg border border-success/15 bg-success/[0.03] px-3 py-2"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs font-medium text-foreground">{candidate.domain}</p>
              <Badge variant="success" className="px-1.5 py-0 text-[9px] font-normal">
                Авто
              </Badge>
            </div>
            <p className="mt-1 text-[10px] leading-relaxed text-muted-foreground">
              score {scoreLabel(candidate.score)} · {candidate.sources.map((source) => SOURCE_LABELS[source] ?? source).join(", ") || "—"}
            </p>
            {candidate.best_url ? (
              <a
                href={candidate.best_url}
                target="_blank"
                rel="noreferrer noopener"
                className="mt-1 block truncate text-[10px] text-primary hover:underline"
              >
                {candidate.best_url}
              </a>
            ) : null}
          </div>
        ))}
      </div>
    </div>
  );
}

export function CompetitorDiscoveryPanel({
  projectId,
  currentCount,
}: {
  projectId: number;
  currentCount: number;
}) {
  const queryClient = useQueryClient();
  const latestQuery = useLatestDiscovery(projectId);
  const projectsQuery = useProjects();
  const modulesQuery = useModules();
  const previousStatus = useRef<string | null>(null);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [limitError, setLimitError] = useState<string | null>(null);
  const project = projectsQuery.data?.find((item) => item.id === projectId) ?? null;
  const projectQueries = project?.queries ?? [];
  const mainQuery =
    projectQueries.find((item) => item.is_main)?.text ??
    projectQueries.find((item) => item.id === project?.main_query_id)?.text ??
    projectQueries[0]?.text ??
    "";
  const [mode, setMode] = useState<DiscoveryMode>("semrush");
  const [query, setQuery] = useState(mainQuery);
  const [queryTouched, setQueryTouched] = useState(false);
  const [includeKeywords, setIncludeKeywords] = useState(true);
  const modules = modulesQuery.data?.items ?? [];
  const enabledModules = modules.filter((module) => module.enabled);
  const semrushModule = modules.find((module) => module.id === "semrush");
  const semrushDisabled = semrushModule !== undefined && !semrushModule.enabled;
  const semrushUnavailable =
    semrushModule !== undefined && (!semrushModule.enabled || !semrushModule.configured);
  const startDiscovery = useStartDiscovery(projectId);
  const recalibrateDiscovery = useRecalibrateDiscovery(projectId);
  const acceptCandidates = useAcceptCandidates(projectId);
  const rejectCandidates = useRejectCandidates(projectId);
  const discoveryId = activeId ?? latestQuery.data?.id ?? null;
  const discoveryQuery = useDiscovery(projectId, discoveryId);
  const discovery: CompetitorDiscoveryDetail | null =
    discoveryQuery.data ?? latestQuery.data ?? null;
  const running = discovery?.status === "pending" || discovery?.status === "running";
  const pending = useMemo(
    () => (discovery?.candidates ?? []).filter((candidate) => candidate.status === "pending"),
    [discovery],
  );
  const autoAdded = useMemo(
    () => (discovery?.candidates ?? []).filter((candidate) => candidate.status === "auto_added"),
    [discovery],
  );
  const selectedPending = useMemo(
    () => pending.filter((candidate) => selected.has(candidate.id)),
    [pending, selected],
  );

  useEffect(() => {
    setSelected(new Set());
    setLimitError(null);
  }, [discovery?.id]);

  useEffect(() => {
    if (!queryTouched) setQuery(mainQuery);
  }, [mainQuery, queryTouched]);

  useEffect(() => {
    const current = discovery?.status ?? null;
    if (
      current &&
      previousStatus.current !== current &&
      (current === "success" || current === "partial")
    ) {
      void queryClient.invalidateQueries({ queryKey: queryKeys.competitors(projectId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
      void queryClient.invalidateQueries({ queryKey: queryKeys.modules });
      void queryClient.invalidateQueries({ queryKey: ["spend"] });
    }
    previousStatus.current = current;
  }, [discovery?.status, projectId, queryClient]);

  const toggle = (id: number) => {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const handleStart = async () => {
    setLimitError(null);
    const payload: CompetitorDiscoveryStartPayload = {
      mode,
      query: query.trim() ? query.trim() : null,
      include_keywords: includeKeywords,
    };
    try {
      const started = await startDiscovery.mutateAsync(payload);
      setActiveId(started.id);
      toast.success("Поиск конкурентов запущен");
    } catch (error) {
      const inProgressId = getDiscoveryInProgressId(error);
      if (inProgressId !== null) {
        setActiveId(inProgressId);
        toast.info("Поиск уже идёт", { description: "Показываю текущий прогресс." });
        return;
      }
      toast.error(getErrorMessage(error));
    }
  };

  const handleAccept = async () => {
    if (!discovery || selectedPending.length === 0) return;
    setLimitError(null);
    try {
      const result = await acceptCandidates.mutateAsync({
        candidateIds: selectedPending.map((candidate) => candidate.id),
        discoveryId: discovery.id,
      });
      setSelected(new Set());
      const parts = [`добавлено ${result.added.length}`];
      if (result.duplicates.length > 0) parts.push(`дублей ${result.duplicates.length}`);
      if (result.invalid.length > 0) parts.push(`ошибок ${result.invalid.length}`);
      toast.success("Кандидаты обработаны", { description: parts.join(" · ") });
    } catch (error) {
      if (isApiErrorCode(error, "limit_exceeded")) {
        setLimitError(getErrorMessage(error));
        toast.error(getErrorMessage(error));
        return;
      }
      toast.error(getErrorMessage(error));
    }
  };

  const handleReject = async () => {
    if (!discovery || selectedPending.length === 0) return;
    setLimitError(null);
    try {
      const result = await rejectCandidates.mutateAsync({
        candidateIds: selectedPending.map((candidate) => candidate.id),
        discoveryId: discovery.id,
      });
      setSelected(new Set());
      toast.success("Кандидаты отклонены", { description: `Отклонено: ${result.rejected}` });
    } catch (error) {
      toast.error(getErrorMessage(error));
    }
  };

  const handleRecalibrate = async () => {
    try {
      await recalibrateDiscovery.mutateAsync();
      toast.success("Кандидаты пересчитаны");
    } catch (error) {
      toast.error(getErrorMessage(error));
    }
  };

  const calibrationLabel = discovery?.calibration?.active
    ? `Калибровка: порог ${Math.round(discovery.calibration.threshold * 100)}%, по ${discovery.calibration.n_pos} принятым / ${discovery.calibration.n_neg} отклонённым`
    : "Калибровка: мало данных";

  const columns = useMemo<ColumnDef<CompetitorCandidate>[]>(
    () => [
      {
        id: "select",
        header: "",
        enableSorting: false,
        cell: ({ row }) => (
          <input
            type="checkbox"
            checked={selected.has(row.original.id)}
            onChange={() => toggle(row.original.id)}
            aria-label={`Выбрать ${row.original.domain}`}
            className="size-3.5 accent-primary"
          />
        ),
      },
      {
        accessorKey: "domain",
        header: "Домен",
        cell: ({ row }) => (
          <div className="min-w-0 max-w-[220px]">
            <a
              href={row.original.url}
              target="_blank"
              rel="noreferrer noopener"
              className="truncate text-[13px] font-medium text-foreground hover:text-primary"
            >
              {row.original.domain}
            </a>
            {row.original.best_url ? (
              <a
                href={row.original.best_url}
                target="_blank"
                rel="noreferrer noopener"
                className="mt-0.5 block truncate font-mono text-[10px] text-primary/80 hover:underline"
                title={row.original.best_url}
              >
                {row.original.best_url}
              </a>
            ) : null}
          </div>
        ),
      },
      {
        accessorKey: "score",
        header: "Score",
        cell: ({ row }) => (
          <span className="text-xs tabular-nums text-foreground">
            {scoreLabel(row.original.score)}
          </span>
        ),
      },
      {
        id: "sources",
        header: "Источники",
        enableSorting: false,
        cell: ({ row }) => (
          <div className="flex max-w-[160px] flex-wrap gap-1">
            {row.original.sources.map((source) => (
              <Badge key={source} variant="outline" className="px-1.5 py-0 text-[9px] font-normal">
                {SOURCE_LABELS[source] ?? source}
              </Badge>
            ))}
          </div>
        ),
      },
      {
        accessorKey: "reason",
        header: "Почему",
        cell: ({ row }) => (
          <p className="line-clamp-2 max-w-[260px] text-[10px] leading-relaxed text-muted-foreground" title={row.original.reason}>
            {row.original.reason}
          </p>
        ),
      },
    ],
    [selected],
  );

  if (latestQuery.error) {
    return (
      <ErrorState error={latestQuery.error} onRetry={() => void latestQuery.refetch()} />
    );
  }

  return (
    <section className="panel p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-border bg-surface-2">
            <Radar className="size-4 text-subtle" />
          </div>
          <div>
            <h3 className="font-display text-sm font-semibold text-foreground">
              Автоподбор конкурентов
            </h3>
            <p className="mt-0.5 max-w-2xl text-xs leading-relaxed text-muted-foreground">
              Система ищет домены в SemRush или во всех включённых источниках, сильные добавляет
              сама, остальные показывает как предложения.
            </p>
          </div>
        </div>
        <Button
          type="button"
          variant={discovery && !running ? "secondary" : "default"}
          onClick={() => void handleStart()}
          disabled={
            startDiscovery.isPending ||
            running ||
            (mode === "semrush" && semrushUnavailable)
          }
        >
          {startDiscovery.isPending || running ? (
            <Loader2 className="size-4 animate-spin" />
          ) : discovery ? (
            <RefreshCw />
          ) : (
            <Radar />
          )}
          {running ? "Поиск идёт" : discovery ? "Найти заново" : "Найти конкурентов"}
        </Button>
      </div>

      <div className="mt-4 space-y-3 rounded-xl border border-border bg-surface-2 p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="text-xs font-medium text-foreground">Режим автопоиска</p>
            <p className="mt-0.5 max-w-xl text-[11px] leading-relaxed text-muted-foreground">
              «SemRush по запросу» ищет домены и ключи по одному запросу. «Все источники» добавляет
              SERP, Keys.so и SemRush.
            </p>
          </div>
          <SegmentedControl
            label="Режим автопоиска"
            options={DISCOVERY_MODE_OPTIONS}
            value={mode}
            onChange={setMode}
          />
        </div>

        <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_minmax(0,360px)] lg:items-start">
          <div className="space-y-1.5">
            <Label htmlFor="discovery-query">Запрос для поиска</Label>
            <Input
              id="discovery-query"
              list={`discovery-query-options-${projectId}`}
              value={query}
              onChange={(event) => {
                setQueryTouched(true);
                setQuery(event.target.value);
              }}
              placeholder={mainQuery || "Главный запрос проекта"}
              autoComplete="off"
            />
            <datalist id={`discovery-query-options-${projectId}`}>
              {projectQueries.map((item) => (
                <option key={item.id} value={item.text} />
              ))}
            </datalist>
            <p className="text-[11px] leading-relaxed text-muted-foreground">
              Пусто — главный запрос проекта{mainQuery ? `: ${mainQuery}` : " (не задан)"}. Можно
              выбрать запрос из подсказок или вписать свой.
            </p>
          </div>

          <div className="flex items-start gap-2.5 rounded-xl border border-border bg-control px-3 py-2.5">
            <Switch
              id="discovery-include-keywords"
              checked={includeKeywords}
              onCheckedChange={setIncludeKeywords}
            />
            <div>
              <Label
                htmlFor="discovery-include-keywords"
                className="text-xs leading-snug text-foreground"
              >
                Автоматически добавить ключи конкурентов в запросы проекта
              </Label>
              <p className="mt-1 text-[10px] leading-relaxed text-muted-foreground">
                Новые ключи без дублей, до лимита {QUERY_LIMITS.max} запросов.
              </p>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[10px] text-subtle">Включённые модули:</span>
          {modulesQuery.isLoading ? (
            <span className="text-[10px] text-subtle">загружаются…</span>
          ) : enabledModules.length > 0 ? (
            enabledModules.map((module) => (
              <Badge
                key={module.id}
                variant={module.configured && module.state === "ok" ? "success" : "warning"}
                className="px-2 py-0.5 text-[10px] font-normal"
              >
                {module.name}
              </Badge>
            ))
          ) : (
            <span className="text-[10px] text-muted-foreground">нет включённых модулей</span>
          )}
        </div>

        {semrushUnavailable ? (
          <div
            role="alert"
            className="flex flex-col gap-3 rounded-xl border border-warning/25 bg-warning/[0.05] px-3 py-2.5 sm:flex-row sm:items-center sm:justify-between"
          >
            <div className="flex items-start gap-2">
              <AlertTriangle
                className="mt-0.5 size-3.5 shrink-0 text-warning"
                strokeWidth={1.75}
                aria-hidden
              />
              <div>
                <p className="text-xs font-medium text-foreground">
                  {semrushDisabled ? "SemRush выключен" : "SemRush не настроен"}
                </p>
                <p className="mt-0.5 text-[11px] leading-relaxed text-muted-foreground">
                  {semrushDisabled
                    ? "Режим «SemRush по запросу» сейчас недоступен. Выберите «Все источники» или включите модуль SemRush."
                    : "Для режима «SemRush по запросу» нужен API-ключ SemRush. Настройте модуль или выберите «Все источники»."}
                </p>
              </div>
            </div>
            <div className="flex shrink-0 flex-wrap gap-2">
              <Button
                type="button"
                size="sm"
                variant="secondary"
                onClick={() => setMode("combined")}
              >
                <Radar className="size-3.5" aria-hidden />
                Искать по всем источникам
              </Button>
              <Button asChild size="sm" variant="ghost">
                <Link to={routeTo(ROUTES.modules, { project: projectId, tab: "semrush" })}>
                  Открыть Модули
                  <ArrowRight className="size-3.5" aria-hidden />
                </Link>
              </Button>
            </div>
          </div>
        ) : null}
      </div>

      {latestQuery.isLoading ? (
        <Skeleton className="mt-4 h-24 w-full" />
      ) : !discovery ? (
        <div className="mt-4 rounded-xl border border-dashed border-border bg-surface-2 px-4 py-5 text-center">
          <p className="text-xs font-medium text-foreground">Поиск ещё не запускался</p>
          <p className="mt-1 text-[11px] text-muted-foreground">
            Запустите поиск — это займёт около минуты и не изменит ручных конкурентов.
          </p>
        </div>
      ) : (
        <div className="mt-4 space-y-4">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={statusVariant(discovery.status)}>
              {DISCOVERY_STATUS_LABELS[discovery.status] ?? discovery.status}
            </Badge>
            <span className="text-[11px] text-muted-foreground">
              {discovery.finished_at
                ? formatDateTime(discovery.finished_at)
                : discovery.started_at
                  ? formatDateTime(discovery.started_at)
                  : formatDateTime(discovery.created_at)}
            </span>
            <span className="text-[11px] text-muted-foreground">
              Режим: {DISCOVERY_MODE_LABELS[discovery.mode] ?? discovery.mode}
            </span>
            {discovery.stats.query ? (
              <span
                className="max-w-[240px] truncate text-[11px] text-muted-foreground"
                title={discovery.stats.query}
              >
                Запрос: {discovery.stats.query}
              </span>
            ) : null}
            {running ? (
              <span className="inline-flex items-center gap-1 text-[11px] text-primary">
                <Loader2 className="size-3 animate-spin" />
                обновляется автоматически
              </span>
            ) : null}
          </div>

          {discovery.error ? (
            <div className="flex items-start gap-2 rounded-lg border border-destructive/20 bg-destructive/[0.05] px-3 py-2 text-[11px] text-destructive">
              <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
              <p>{discovery.error}</p>
            </div>
          ) : null}

          {Object.keys(discovery.source_statuses).length > 0 ? (
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {Object.entries(discovery.source_statuses).map(([name, status]) => (
                <DiscoverySourceStatusRow key={name} name={name} status={status} />
              ))}
            </div>
          ) : null}

          {discovery.stats.keywords ? (
            <KeywordStatsBlock stats={discovery.stats.keywords} queries={projectQueries} />
          ) : null}

          {!running ? (
            <div className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-surface-2 px-3 py-2 text-[11px] text-muted-foreground">
              <span>{calibrationLabel}</span>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                className="h-6 px-2 text-[10px]"
                onClick={() => void handleRecalibrate()}
                disabled={recalibrateDiscovery.isPending}
              >
                {recalibrateDiscovery.isPending ? (
                  <Loader2 className="size-3 animate-spin" />
                ) : (
                  <RefreshCw className="size-3" />
                )}
                Пересчитать
              </Button>
              <span>Кандидатов: {formatNumber(discovery.stats.candidates ?? discovery.candidates.length)}</span>
              <span>Авто: {formatNumber(discovery.stats.auto_added ?? autoAdded.length)}</span>
              <span>Предложений: {formatNumber(discovery.stats.suggestions ?? pending.length)}</span>
              {typeof discovery.stats.valid_competitors === "number" ? (
                <span>В реестре: {formatNumber(discovery.stats.valid_competitors)}</span>
              ) : null}
            </div>
          ) : null}

          {!running && pending.length > 0 ? (
            <div className="space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-[11px] text-muted-foreground">
                  Предложения: {pending.length}
                </p>
                <div className="flex gap-2">
                  <Button
                    type="button"
                    size="sm"
                    onClick={() => void handleAccept()}
                    disabled={selectedPending.length === 0 || acceptCandidates.isPending}
                  >
                    {acceptCandidates.isPending ? <Loader2 className="size-3.5 animate-spin" /> : <CheckCircle2 className="size-3.5" />}
                    Добавить выбранные
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    onClick={() => void handleReject()}
                    disabled={selectedPending.length === 0 || rejectCandidates.isPending}
                  >
                    {rejectCandidates.isPending ? <Loader2 className="size-3.5 animate-spin" /> : <X className="size-3.5" />}
                    Отклонить
                  </Button>
                </div>
              </div>
              {limitError ? (
                <p className="rounded-lg border border-warning/25 bg-warning/[0.06] px-3 py-2 text-[11px] text-warning">
                  {limitError}. Удалите лишние домены или оставьте предложения на потом.
                </p>
              ) : null}
              {currentCount >= COMPETITOR_LIMITS.max ? (
                <p className="text-[11px] text-warning">
                  В проекте уже {COMPETITOR_LIMITS.max} конкурентов — добавление новых недоступно.
                </p>
              ) : null}
              <DataTable
                columns={columns}
                data={pending}
                getRowId={(candidate) => String(candidate.id)}
                initialSorting={[{ id: "score", desc: true }]}
                emptyMessage="Предложений нет."
              />
            </div>
          ) : !running ? (
            <p className="text-[11px] text-muted-foreground">
              Новых предложений нет — все сильные кандидаты уже добавлены.
            </p>
          ) : null}

          {!running ? <AutoAddedList candidates={autoAdded} /> : null}
        </div>
      )}
    </section>
  );
}
