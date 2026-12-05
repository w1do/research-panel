import { Activity, History } from "lucide-react";

import { EmptyState } from "@/components/common/empty-state";
import { RunStatusBadge } from "@/components/common/status-badge";
import type { RunSummary } from "@/api/types";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

interface MonitoringRunsProps {
  runs: RunSummary[];
  selectedRunId: number | null;
  onSelect: (runId: number) => void;
}

export function MonitoringRuns({ runs, selectedRunId, onSelect }: MonitoringRunsProps) {
  return (
    <section className="glass-panel overflow-hidden">
      <div className="flex items-center justify-between border-b border-white/[0.06] px-4 py-3.5">
        <div className="flex items-center gap-2">
          <History className="size-4 text-muted-foreground" />
          <h3 className="text-sm font-medium text-foreground">Снимки мониторинга</h3>
        </div>
        <span className="text-[11px] tabular-nums text-muted-foreground">{runs.length}</span>
      </div>

      {runs.length === 0 ? (
        <div className="p-3">
          <EmptyState
            compact
            icon={Activity}
            title="Снимков ещё нет"
            description="После ночного прогона здесь появится история изменений."
          />
        </div>
      ) : (
        <ul className="max-h-[460px] space-y-1 overflow-y-auto p-1.5">
          {runs.map((run) => {
            const active = run.id === selectedRunId;
            return (
              <li key={run.id}>
                <button
                  type="button"
                  onClick={() => onSelect(run.id)}
                  className={cn(
                    "w-full rounded-lg border px-2.5 py-2.5 text-left transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-ring/40",
                    active
                      ? "border-primary/25 bg-primary/[0.06]"
                      : "border-transparent hover:bg-white/[0.03]",
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <RunStatusBadge status={run.status} />
                    <span className="text-[10px] tabular-nums text-muted-foreground/60">
                      #{run.id}
                    </span>
                  </div>
                  <p className="mt-1.5 text-[11px] text-muted-foreground">
                    {formatDateTime(run.started_at)}
                  </p>
                  {run.error ? (
                    <p className="mt-1 line-clamp-1 text-[10px] text-destructive/90" title={run.error}>
                      {run.error}
                    </p>
                  ) : null}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
