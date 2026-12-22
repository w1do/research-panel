import { FilePlus2, FileText, Loader2, Plus } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";

import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useBrief, useBriefs, useCreateBrief } from "@/api/hooks/use-briefs";
import { useRunAnalysis } from "@/api/hooks/use-research";
import type { ContentBrief } from "@/api/types";
import { getErrorMessage } from "@/lib/errors";
import { formatDateTime, formatModelName, pluralRu } from "@/lib/format";
import { cn } from "@/lib/utils";

import { PAGE_TYPE_LABELS } from "./analysis-labels";
import { BriefCreateDialog } from "./brief-create-dialog";
import { BriefView } from "./brief-view";

function statusBadge(status: ContentBrief["status"]) {
  if (status === "success") return <Badge variant="success">Готов</Badge>;
  if (status === "error") return <Badge variant="danger">Ошибка</Badge>;
  return (
    <Badge variant="warning" className="gap-1">
      <Loader2 className="size-3 animate-spin" />
      Генерируется
    </Badge>
  );
}

interface BriefsTabProps {
  runId: number;
  projectId: number | null;
  canCreate: boolean;
  focusBriefId?: number | null;
  onFocusHandled?: () => void;
}

export function BriefsTab({
  runId,
  projectId,
  canCreate,
  focusBriefId,
  onFocusHandled,
}: BriefsTabProps) {
  const briefsQuery = useBriefs(runId);
  const analysisQuery = useRunAnalysis(runId, canCreate);
  const createBrief = useCreateBrief(runId);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const briefs = useMemo(() => briefsQuery.data ?? [], [briefsQuery.data]);
  const selectedBrief = useBrief(selectedId);

  useEffect(() => {
    if (focusBriefId) {
      setSelectedId(focusBriefId);
      onFocusHandled?.();
      return;
    }
    if (selectedId === null && briefs.length > 0) {
      setSelectedId(briefs[0].id);
    }
  }, [briefs, focusBriefId, onFocusHandled, selectedId]);

  const retry = async (brief: ContentBrief) => {
    try {
      const created = await createBrief.mutateAsync({
        cluster_id: brief.cluster_id,
        keyword: brief.target_keyword,
        page_type: brief.page_type,
        model: brief.model,
      });
      setSelectedId(created.id);
      toast.success("Бриф создан заново", { description: created.target_keyword });
    } catch (error) {
      toast.error(getErrorMessage(error));
    }
  };

  if (briefsQuery.isLoading) {
    return (
      <div className="grid gap-3 lg:grid-cols-[280px_minmax(0,1fr)]">
        <Skeleton className="h-64 w-full" />
        <Skeleton className="h-96 w-full" />
      </div>
    );
  }

  if (briefsQuery.error) {
    return <ErrorState error={briefsQuery.error} onRetry={() => void briefsQuery.refetch()} />;
  }

  const createDialog = (
    <BriefCreateDialog
      runId={runId}
      projectId={projectId}
      open={createOpen}
      onOpenChange={setCreateOpen}
      clusters={analysisQuery.data?.clusters ?? []}
      onCreated={(brief) => setSelectedId(brief.id)}
    />
  );

  if (briefs.length === 0) {
    return (
      <div className="space-y-3">
        <EmptyState
          icon={FileText}
          title={canCreate ? "Брифов пока нет" : "Брифы появятся после завершения"}
          description={
            canCreate
              ? "Сгенерируйте бриф по кластеру из анализа или по произвольному ключу."
              : "Сначала дождитесь завершения прогона — анализ и брифы строятся по снимку выдачи."
          }
          action={
            canCreate ? (
              <Button type="button" onClick={() => setCreateOpen(true)}>
                <FilePlus2 />
                Создать бриф
              </Button>
            ) : undefined
          }
        />
        {createDialog}
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-[11px] text-muted-foreground">
          {briefs.length}{" "}
          {pluralRu(briefs.length, ["бриф", "брифа", "брифов"])} · новые сверху
        </p>
        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={() => setCreateOpen(true)}
          disabled={!canCreate}
        >
          <Plus />
          Создать бриф
        </Button>
      </div>

      <div className="grid gap-3 lg:grid-cols-[280px_minmax(0,1fr)]">
        <div className="space-y-2">
          {briefs.map((brief) => (
            <button
              key={brief.id}
              type="button"
              onClick={() => setSelectedId(brief.id)}
              aria-current={selectedId === brief.id ? "true" : undefined}
              className={cn(
                "w-full rounded-xl border p-3 text-left transition-colors",
                selectedId === brief.id
                  ? "border-strong bg-surface-3"
                  : "border-border bg-surface-2 hover:border-border",
              )}
            >
              <div className="flex items-center justify-between gap-2">
                {statusBadge(brief.status)}
                <span className="text-[10px] text-muted-foreground">
                  {formatDateTime(brief.created_at)}
                </span>
              </div>
              <p className="mt-1.5 line-clamp-2 text-xs font-medium text-foreground">
                {brief.target_keyword}
              </p>
              <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[10px] text-muted-foreground">
                <span>{PAGE_TYPE_LABELS[brief.page_type]}</span>
                <span>·</span>
                <span>{formatModelName(brief.model)}</span>
              </div>
              {brief.cluster_id ? (
                <p className="mt-1 text-[10px] text-subtle">
                  кластер {brief.cluster_id}
                </p>
              ) : null}
            </button>
          ))}
        </div>

        <div className="min-w-0">
          {selectedBrief.isLoading ? (
            <Skeleton className="h-96 w-full" />
          ) : selectedBrief.error ? (
            <ErrorState error={selectedBrief.error} onRetry={() => void selectedBrief.refetch()} />
          ) : selectedBrief.data ? (
            <BriefView
              brief={selectedBrief.data}
              projectId={projectId}
              analysis={analysisQuery.data ?? null}
              onRetry={() => void retry(selectedBrief.data)}
              isRetrying={createBrief.isPending}
            />
          ) : (
            <EmptyState
              icon={FileText}
              title="Выберите бриф"
              description="Слева — история брифов этого прогона."
              compact
            />
          )}
        </div>
      </div>

      {createDialog}
    </div>
  );
}
