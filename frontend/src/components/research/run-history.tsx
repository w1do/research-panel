import { History, Loader2, RotateCw } from "lucide-react";
import { Link } from "react-router";

import { EmptyState } from "@/components/common/empty-state";
import { RunStatusBadge } from "@/components/common/status-badge";
import { Button } from "@/components/ui/button";
import type { RunSummary } from "@/api/types";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

interface RunHistoryProps {
  runs: RunSummary[];
  selectedRunId: number | null;
  onSelect: (runId: number) => void;
  onRetry: (runId: number) => void;
  retryingRunId: number | null;
}

export function RunHistory({
  runs,
  selectedRunId,
  onSelect,
  onRetry,
  retryingRunId,
}: RunHistoryProps) {
  return (
    <section className="glass-panel overflow-hidden">
      <div className="flex items-center justify-between border-b border-white/[0.06] px-4 py-3.5">
        <div className="flex items-center gap-2">
          <History className="size-4 text-muted-foreground" />
          <h3 className="text-sm font-medium text-foreground">История прогонов</h3>
        </div>
        <span className="text-[11px] tabular-nums text-muted-foreground">{runs.length}</span>
      </div>

      {runs.length === 0 ? (
        <div className="p-3">
          <EmptyState
            compact
            icon={History}
            title="Прогонов ещё нет"
            description="Запустите первый ресерч — результат сохранится здесь."
          />
        </div>
      ) : (
        <ul className="max-h-[620px] space-y-1 overflow-y-auto p-1.5">
          {runs.map((run) => {
            const active = run.id === selectedRunId;
            return (
              <li
                key={run.id}
                className={cn(
                  "group flex items-stretch gap-1 rounded-lg border transition-colors",
                  active
                    ? "border-primary/25 bg-primary/[0.06]"
                    : "border-transparent hover:bg-white/[0.03]",
                )}
              >
                <button
                  type="button"
                  onClick={() => onSelect(run.id)}
                  className="min-w-0 flex-1 px-2.5 py-2.5 text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-ring/40"
                >
                  <div className="flex items-center justify-between gap-2">
                    <RunStatusBadge status={run.status} />
                    <span className="text-[10px] tabular-nums text-muted-foreground/60">
                      #{run.id}
                    </span>
                  </div>
                  <p className="mt-1.5 truncate text-xs text-foreground" title={run.query_text ?? "Без запроса"}>
                    {run.query_text ?? "Без запроса"}
                  </p>
                  <p className="mt-0.5 text-[10px] text-muted-foreground/70">
                    {formatDateTime(run.started_at)}
                  </p>
                </button>
                <div className="flex items-center pr-1.5">
                  <Button
                    variant="ghost"
                    size="icon"
                    className="size-7 text-muted-foreground/50 hover:text-foreground"
                    onClick={() => onRetry(run.id)}
                    disabled={retryingRunId === run.id}
                    aria-label={`Повторить прогон #${run.id}`}
                    title="Повторить прогон"
                  >
                    {retryingRunId === run.id ? (
                      <Loader2 className="size-3.5 animate-spin" />
                    ) : (
                      <RotateCw className="size-3.5" />
                    )}
                  </Button>
                </div>
              </li>
            );
          })}
        </ul>
      )}
      <div className="border-t border-white/[0.06] px-4 py-2.5">
        <Link
          to="/monitoring"
          className="text-[11px] text-muted-foreground transition-colors hover:text-primary"
        >
          Перейти к мониторингу →
        </Link>
      </div>
    </section>
  );
}
