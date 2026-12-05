import { useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  FolderKanban,
  Loader2,
  Play,
  Search,
  Sparkles,
  Star,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { toast } from "sonner";

import { ConfigRequiredNotice } from "@/components/common/config-required-notice";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { PageHeaderSkeleton } from "@/components/common/skeletons";
import { RunDetailView } from "@/components/research/run-detail";
import { RunHistory } from "@/components/research/run-history";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { useRuns, useRun, useRetryRun, useStartResearch } from "@/api/hooks/use-research";
import { queryKeys } from "@/api/query-keys";
import { useProjectContext } from "@/hooks/use-project-context";
import { COMPETITOR_LIMITS } from "@/lib/constants";
import {
  getConfigurationErrorCode,
  getErrorMessage,
  isApiErrorCode,
  type ConfigurationErrorCode,
} from "@/lib/errors";
import { ROUTES, routeTo } from "@/lib/routes";
import { cn } from "@/lib/utils";

function readRunId(value: string | null): number | null {
  if (!value) return null;
  const parsed = Number(value);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
}

type QueryMode = "project" | "custom";

export function ResearchPage() {
  const { project, projectId, isLoading, error, refetch } = useProjectContext();
  const [searchParams, setSearchParams] = useSearchParams();
  const queryClient = useQueryClient();

  const [mode, setMode] = useState<QueryMode>("project");
  const [queryId, setQueryId] = useState<number | null>(null);
  const [customQuery, setCustomQuery] = useState("");
  const [configError, setConfigError] = useState<ConfigurationErrorCode | null>(null);

  const selectedQuery =
    project?.queries.find((query) => query.id === queryId) ??
    project?.queries.find((query) => query.id === project.main_query_id) ??
    project?.queries[0] ??
    null;

  const runsQuery = useRuns(projectId, "research");
  const runs = runsQuery.data ?? [];
  const runParam = readRunId(searchParams.get("run"));
  const selectedRunId = runParam ?? runs[0]?.id ?? null;
  const runQuery = useRun(selectedRunId);
  const startResearch = useStartResearch(projectId ?? 0);
  const retryRun = useRetryRun();
  const completedRunRef = useRef<number | null>(null);

  useEffect(() => {
    const run = runQuery.data;
    if (!run) return;
    if (run.status === "pending" || run.status === "running") return;
    if (completedRunRef.current === run.id) return;
    completedRunRef.current = run.id;
    void queryClient.invalidateQueries({ queryKey: queryKeys.runs(projectId ?? 0, "research") });
    void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
  }, [runQuery.data, projectId, queryClient]);

  useEffect(() => {
    setConfigError(null);
  }, [projectId]);

  const selectRun = (runId: number) => {
    setSearchParams((previous) => {
      const next = new URLSearchParams(previous);
      next.set("run", String(runId));
      return next;
    });
  };

  const handleStart = async () => {
    if (!projectId) return;
    setConfigError(null);
    if (mode === "custom" && !customQuery.trim()) {
      toast.error("Введите запрос для ресерча");
      return;
    }
    if (mode === "project" && !selectedQuery) {
      toast.error("В проекте нет ключевых запросов");
      return;
    }

    try {
      const run = await startResearch.mutateAsync(
        mode === "custom"
          ? { query: customQuery.trim() }
          : { query_id: selectedQuery?.id },
      );
      toast.success("Ресерч запущен", { description: run.query_text ?? undefined });
      selectRun(run.id);
    } catch (mutationError) {
      const code = getConfigurationErrorCode(mutationError);
      if (code) {
        setConfigError(code);
        return;
      }
      if (isApiErrorCode(mutationError, "run_in_progress")) return;
      toast.error(getErrorMessage(mutationError));
    }
  };

  const handleRetry = (runId: number) => {
    retryRun.mutate(runId, {
      onSuccess: (run) => {
        toast.success("Прогон перезапущен", { description: run.query_text ?? undefined });
        selectRun(run.id);
      },
      onError: (mutationError) => {
        if (isApiErrorCode(mutationError, "run_in_progress")) return;
        const code = getConfigurationErrorCode(mutationError);
        if (code) {
          setConfigError(code);
          return;
        }
        toast.error(getErrorMessage(mutationError));
      },
    });
  };

  if (isLoading) {
    return (
      <div className="space-y-6">
        <PageHeaderSkeleton />
        <Skeleton className="h-36 w-full rounded-2xl" />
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
        title="Нет проектов для ресерча"
        description="Создайте проект в Workspace, добавьте ключевые запросы и конкурентов."
        action={
          <Button asChild>
            <Link to={ROUTES.workspace}>Перейти в Workspace</Link>
          </Button>
        }
      />
    );
  }

  const canStart =
    mode === "custom" ? customQuery.trim().length > 0 : selectedQuery !== null;
  const retryingRunId = retryRun.isPending ? (retryRun.variables ?? null) : null;

  return (
    <div className="space-y-6">
      <header className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="eyebrow">Поиск · {project.name}</p>
          <h2 className="page-title mt-1.5">Ресерч выдачи</h2>
          <p className="mt-2 max-w-xl text-sm leading-relaxed text-muted-foreground">
            Один прогон собирает ТОП-10, мета-теги конкурентов, семантику,
            упущенные ключи и рекомендации LLM.
          </p>
        </div>
        <div className="flex flex-wrap gap-2 text-[11px] text-muted-foreground">
          <span className="rounded-full border border-white/[0.08] bg-white/[0.02] px-2.5 py-1">
            {project.search_engine === "yandex" ? "Яндекс" : "Google"}
          </span>
          <span className="rounded-full border border-white/[0.08] bg-white/[0.02] px-2.5 py-1">
            {project.device === "mobile" ? "Mobile" : "Desktop"}
          </span>
          <span className="rounded-full border border-white/[0.08] bg-white/[0.02] px-2.5 py-1">
            {project.language?.toUpperCase() || "RU"}
          </span>
        </div>
      </header>

      {configError ? (
        <ConfigRequiredNotice code={configError} projectId={projectId} />
      ) : null}

      <section className="glass-panel relative overflow-hidden p-5 sm:p-6">
        <div
          className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-primary/50 to-transparent"
          aria-hidden
        />
        <div className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
          <div className="min-w-0 flex-1 space-y-3">
            <div className="flex items-center gap-2">
              <div className="inline-flex rounded-lg border border-white/[0.08] bg-black/20 p-0.5">
                <button
                  type="button"
                  onClick={() => setMode("project")}
                  className={cn(
                    "rounded-md px-3 py-1.5 text-xs font-medium transition-colors",
                    mode === "project"
                      ? "bg-white/[0.08] text-foreground"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  Запрос проекта
                </button>
                <button
                  type="button"
                  onClick={() => setMode("custom")}
                  className={cn(
                    "rounded-md px-3 py-1.5 text-xs font-medium transition-colors",
                    mode === "custom"
                      ? "bg-white/[0.08] text-foreground"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  Свой запрос
                </button>
              </div>
              {mode === "project" && selectedQuery?.is_main ? (
                <span className="inline-flex items-center gap-1 text-[11px] text-primary">
                  <Star className="size-3 fill-primary" />
                  главный
                </span>
              ) : null}
            </div>

            {mode === "project" ? (
              project.queries.length > 0 ? (
                <Select
                  value={selectedQuery ? String(selectedQuery.id) : undefined}
                  onValueChange={(value) => setQueryId(Number(value))}
                >
                  <SelectTrigger className="h-11 w-full max-w-xl" aria-label="Ключевой запрос">
                    <SelectValue placeholder="Выберите запрос" />
                  </SelectTrigger>
                  <SelectContent className="max-w-xl">
                    {project.queries.map((query) => (
                      <SelectItem key={query.id} value={String(query.id)}>
                        <span className="flex items-center gap-2">
                          {query.is_main ? <Star className="size-3 fill-primary text-primary" /> : null}
                          {query.text}
                        </span>
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              ) : (
                <p className="text-sm text-muted-foreground">
                  В проекте нет запросов — добавьте их в настройках проекта.
                </p>
              )
            ) : (
              <Input
                value={customQuery}
                onChange={(event) => setCustomQuery(event.target.value)}
                placeholder="Введите запрос, например: ремонт квартир под ключ Москва"
                className="h-11 w-full max-w-xl"
                aria-label="Свой запрос"
              />
            )}

            {!project.competitors_ready ? (
              <div className="flex flex-wrap items-center gap-2 rounded-lg border border-warning/20 bg-warning/[0.05] px-3 py-2 text-[11px] text-warning">
                <AlertTriangle className="size-3.5 shrink-0" />
                Меньше {COMPETITOR_LIMITS.min} конкурентов — анализ будет неполным. Сейчас{" "}
                {project.competitors_count}.
                <Link
                  to={routeTo(ROUTES.competitors, { project: project.id })}
                  className="ml-auto font-medium underline-offset-4 hover:underline"
                >
                  Добавить
                </Link>
              </div>
            ) : null}
          </div>

          <Button
            size="lg"
            className="w-full shrink-0 sm:w-auto"
            onClick={() => void handleStart()}
            disabled={!canStart || startResearch.isPending}
          >
            {startResearch.isPending ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <Play className="size-4" />
            )}
            Запустить ресерч
          </Button>
        </div>
      </section>

      <div className="grid items-start gap-5 xl:grid-cols-[300px_minmax(0,1fr)]">
        <div className="space-y-3">
          <RunHistory
            runs={runs}
            selectedRunId={selectedRunId}
            onSelect={selectRun}
            onRetry={handleRetry}
            retryingRunId={retryingRunId}
          />
          <div className="surface flex items-start gap-2 px-3.5 py-3 text-[11px] leading-relaxed text-muted-foreground">
            <Sparkles className="mt-0.5 size-3.5 shrink-0 text-primary" />
            Повтор прогона создаёт новый снимок, не перезаписывая историю.
          </div>
        </div>

        <section className="glass-panel min-h-[420px] p-5 sm:p-6">
          {runQuery.isLoading ? (
            <div className="space-y-4">
              <Skeleton className="h-6 w-64" />
              <Skeleton className="h-20 w-full" />
              <Skeleton className="h-10 w-full" />
              <Skeleton className="h-64 w-full" />
            </div>
          ) : runQuery.error ? (
            <ErrorState error={runQuery.error} onRetry={() => void runQuery.refetch()} />
          ) : runQuery.data ? (
            <RunDetailView run={runQuery.data} />
          ) : (
            <EmptyState
              icon={Search}
              title="Запустите первый ресерч"
              description="Выберите запрос проекта или введите свой — соберём выдачу, семантику и рекомендации."
            />
          )}
        </section>
      </div>
    </div>
  );
}

