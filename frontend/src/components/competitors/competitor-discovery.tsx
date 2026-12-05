import type { ColumnDef } from "@tanstack/react-table";
import {
  AlertTriangle,
  CheckCircle2,
  Loader2,
  Radar,
  RefreshCw,
  Sparkles,
  X,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { DataTable } from "@/components/common/data-table";
import { ErrorState } from "@/components/common/error-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  useAcceptCandidates,
  useDiscovery,
  useLatestDiscovery,
  useRecalibrateDiscovery,
  useRejectCandidates,
  useStartDiscovery,
} from "@/api/hooks/use-competitors";
import type {
  CompetitorCandidate,
  CompetitorDiscoveryDetail,
  DiscoverySourceStatus,
} from "@/api/types";
import {
  getDiscoveryInProgressId,
  getErrorMessage,
  isApiErrorCode,
} from "@/lib/errors";
import { formatDateTime, formatNumber } from "@/lib/format";
import { queryKeys } from "@/api/query-keys";
import { COMPETITOR_LIMITS } from "@/lib/constants";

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

const SOURCE_STATUS_LABELS: Record<string, string> = {
  success: "Успешно",
  empty: "Пусто",
  error: "Ошибка",
  disabled: "Отключён",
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

function DiscoverySourceStatusRow({
  name,
  status,
}: {
  name: string;
  status: DiscoverySourceStatus;
}) {
  const label = SOURCE_STATUS_LABELS[status.status] ?? status.status;
  return (
    <div className="rounded-lg border border-white/[0.06] bg-black/20 px-3 py-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs font-medium text-foreground/85">
          {name === "serpapi" ? "SerpAPI" : name === "keysso" ? "Keys.so" : name === "semrush" ? "SemRush" : name}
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

function AutoAddedList({ candidates }: { candidates: CompetitorCandidate[] }) {
  if (candidates.length === 0) return null;
  return (
    <div>
      <p className="flex items-center gap-1.5 text-[11px] uppercase tracking-[0.12em] text-success">
        <Sparkles className="size-3" />
        Добавлены автоматически: {candidates.length}
      </p>
      <div className="mt-2 grid gap-2 sm:grid-cols-2">
        {candidates.map((candidate) => (
          <div
            key={candidate.id}
            className="rounded-lg border border-success/15 bg-success/[0.03] px-3 py-2"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs font-medium text-foreground/90">{candidate.domain}</p>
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
  const previousStatus = useRef<string | null>(null);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [limitError, setLimitError] = useState<string | null>(null);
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
    const current = discovery?.status ?? null;
    if (
      current &&
      previousStatus.current !== current &&
      current !== "pending" &&
      current !== "running"
    ) {
      void queryClient.invalidateQueries({ queryKey: queryKeys.competitors(projectId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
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
    try {
      const started = await startDiscovery.mutateAsync();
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
              className="truncate text-[13px] font-medium text-foreground/90 hover:text-primary"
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
          <span className="text-xs tabular-nums text-foreground/80">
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
    <section className="glass-panel p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-white/[0.08] bg-white/[0.03]">
            <Radar className="size-4 text-primary" />
          </div>
          <div>
            <h3 className="font-display text-sm font-semibold text-foreground">
              Автоподбор конкурентов
            </h3>
            <p className="mt-0.5 max-w-2xl text-xs leading-relaxed text-muted-foreground">
              Система ищет домены по SERP, Keys.so и SemRush, сильные добавляет сама, остальные
              показывает как предложения.
            </p>
          </div>
        </div>
        <Button
          type="button"
          variant={discovery && !running ? "secondary" : "default"}
          onClick={() => void handleStart()}
          disabled={startDiscovery.isPending || running}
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

      {latestQuery.isLoading ? (
        <Skeleton className="mt-4 h-24 w-full" />
      ) : !discovery ? (
        <div className="mt-4 rounded-xl border border-dashed border-white/[0.1] bg-white/[0.01] px-4 py-5 text-center">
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
            <div className="grid gap-2 sm:grid-cols-3">
              {Object.entries(discovery.source_statuses).map(([name, status]) => (
                <DiscoverySourceStatusRow key={name} name={name} status={status} />
              ))}
            </div>
          ) : null}

          {!running ? (
            <div className="flex flex-wrap items-center gap-3 rounded-lg border border-white/[0.06] bg-white/[0.02] px-3 py-2 text-[11px] text-muted-foreground">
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
                <p className="text-[11px] uppercase tracking-[0.12em] text-muted-foreground">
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
