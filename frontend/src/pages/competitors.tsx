import { AlertTriangle, CheckCircle2, Swords } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { AddCompetitorsCard } from "@/components/competitors/add-competitors-card";
import { CompetitorDiscoveryPanel } from "@/components/competitors/competitor-discovery";
import { CompetitorSemrushPanel } from "@/components/competitors/competitor-semrush-panel";
import { CompetitorsTable } from "@/components/competitors/competitors-table";
import { ConfirmDialog } from "@/components/common/confirm-dialog";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { TableSkeleton } from "@/components/common/skeletons";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { useCompetitors, useDeleteCompetitor } from "@/api/hooks/use-competitors";
import type { Competitor } from "@/api/types";
import { useProjectContext } from "@/hooks/use-project-context";
import { COMPETITOR_LIMITS } from "@/lib/constants";
import { getErrorMessage } from "@/lib/errors";
import { pluralRu } from "@/lib/format";

export function CompetitorsPage() {
  const { project, projectId, isLoading: projectsLoading } = useProjectContext();
  const competitorsQuery = useCompetitors(projectId);
  const deleteCompetitor = useDeleteCompetitor(projectId ?? 0);
  const [deleteTarget, setDeleteTarget] = useState<Competitor | null>(null);
  const [inspectDomain, setInspectDomain] = useState<string | null>(null);

  if (projectsLoading) {
    return (
      <div className="space-y-5">
        <div className="h-4 w-96 max-w-full animate-pulse rounded-md bg-surface-2" />
        <TableSkeleton rows={8} />
      </div>
    );
  }

  if (!project && projectId === null) {
    return (
      <EmptyState
        icon={Swords}
        title="Сначала создайте проект"
        description="Конкуренты привязаны к проекту. Создайте проект в Workspace и вернитесь на эту страницу."
      />
    );
  }

  const competitors = competitorsQuery.data ?? [];
  const count = competitors.length;
  const validCount = competitors.filter((competitor) => competitor.is_valid).length;
  const ready = validCount >= COMPETITOR_LIMITS.min;
  const progress = Math.min(100, (validCount / COMPETITOR_LIMITS.max) * 100);

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await deleteCompetitor.mutateAsync(deleteTarget.id);
      toast.success("Конкурент удалён", { description: deleteTarget.domain });
      if (inspectDomain === deleteTarget.domain) setInspectDomain(null);
      setDeleteTarget(null);
    } catch (error) {
      toast.error(getErrorMessage(error));
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-2xl text-base leading-relaxed text-muted-foreground nav:text-xs">
          {project ? `Проект «${project.name}»` : "Проект не выбран"} · домены, по
          которым собирается выдача, тайтлы и семантика.
        </p>
        <Badge variant={ready ? "success" : "warning"} className="h-7 px-3 text-[10px]">
          {ready ? <CheckCircle2 className="size-3.5" /> : <AlertTriangle className="size-3.5" />}
          {ready ? "Анализ полный" : "Анализ неполный"}
        </Badge>
      </div>

      <section className="panel space-y-3 p-5">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="text-sm font-medium text-foreground">
              {validCount} {pluralRu(validCount, ["валидный конкурент", "валидных конкурента", "валидных конкурентов"])}
              <span className="text-muted-foreground"> из {COMPETITOR_LIMITS.max}</span>
            </p>
            <p className="mt-1 text-sm text-muted-foreground nav:text-xs">
              Рекомендуется {COMPETITOR_LIMITS.min}–{COMPETITOR_LIMITS.max} доменов.{" "}
              {ready
                ? "Анализ будет полным."
                : `Меньше ${COMPETITOR_LIMITS.min} — анализ будет неполным.`}{" "}
              Всего ссылок: {count}.
            </p>
          </div>
          <span className="text-[11px] text-subtle">
            заполнено {Math.round(progress)}%
          </span>
        </div>
        <Progress value={progress} />
      </section>

      {projectId !== null ? (
        <CompetitorDiscoveryPanel projectId={projectId} currentCount={validCount} />
      ) : null}

      {projectId !== null && inspectDomain ? (
        <CompetitorSemrushPanel
          projectId={projectId}
          domain={inspectDomain}
          onClose={() => setInspectDomain(null)}
        />
      ) : null}

      {competitorsQuery.error ? (
        <ErrorState error={competitorsQuery.error} onRetry={() => void competitorsQuery.refetch()} />
      ) : competitorsQuery.isLoading ? (
        <TableSkeleton rows={8} />
      ) : (
        <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-5 lg:grid-cols-[340px_minmax(0,1fr)]">
          {projectId !== null ? (
            <AddCompetitorsCard projectId={projectId} currentCount={validCount} />
          ) : null}

          <section className="panel overflow-hidden">
            <div className="flex items-center justify-between gap-3 border-b border-border px-5 py-4">
              <div>
                <h3 className="font-display text-sm font-semibold text-foreground">Домены проекта</h3>
                <p className="mt-0.5 text-xs text-muted-foreground">
                  Валидность проверяется при добавлении.
                </p>
              </div>
              <span className="text-[11px] tabular-nums text-muted-foreground">
                {count} / {COMPETITOR_LIMITS.max}
              </span>
            </div>
            <div className="p-2">
              <CompetitorsTable
                competitors={competitors}
                onDelete={setDeleteTarget}
                onInspect={(competitor) => setInspectDomain(competitor.domain)}
              />
            </div>
          </section>
        </div>
      )}

      <ConfirmDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null);
        }}
        title="Удалить конкурента?"
        description={
          <span>
            Домен <span className="text-foreground">{deleteTarget?.domain}</span> будет
            исключён из следующих прогонов. История останется без изменений.
          </span>
        }
        onConfirm={() => void handleDelete()}
        isLoading={deleteCompetitor.isPending}
      />
    </div>
  );
}
