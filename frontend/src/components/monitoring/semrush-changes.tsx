import { Activity, ArrowDownRight, ArrowUpRight, Loader2, RefreshCw } from "lucide-react";
import { useState } from "react";

import { DomainHistoryChart } from "@/components/common/domain-history-chart";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useDomainOverview, usePositionChanges } from "@/api/hooks/use-semrush";
import type { PositionChange, SemrushChangeType, SemrushChangesKind } from "@/api/types";
import { formatDateTime } from "@/lib/format";
import { semrushSourceLabel } from "@/lib/semrush";
import { cn } from "@/lib/utils";

type ChangeFilter = "all" | SemrushChangeType;

const KIND_OPTIONS: ReadonlyArray<{ value: SemrushChangesKind; label: string }> = [
  { value: "keywords", label: "Ключи" },
  { value: "pages", label: "Страницы" },
];

const CHANGE_OPTIONS: ReadonlyArray<{ value: ChangeFilter; label: string }> = [
  { value: "all", label: "Все" },
  { value: "new", label: "Новые" },
  { value: "lost", label: "Потерянные" },
  { value: "rise", label: "Выросли" },
  { value: "fall", label: "Упали" },
];

const CHANGE_META: Record<
  SemrushChangeType,
  { label: string; variant: "success" | "danger" | "info" | "warning" }
> = {
  new: { label: "Новый", variant: "success" },
  lost: { label: "Потерян", variant: "danger" },
  rise: { label: "Рост", variant: "success" },
  fall: { label: "Падение", variant: "danger" },
};

function ChangeCell({ item }: { item: PositionChange }) {
  const meta = CHANGE_META[item.change];
  const Icon = item.change === "rise" || item.change === "new" ? ArrowUpRight : ArrowDownRight;
  return (
    <Badge variant={meta.variant} className="font-normal">
      <Icon className="size-3" aria-hidden />
      {meta.label}
    </Badge>
  );
}

interface SemrushChangesBlockProps {
  projectId: number | null;
  domain?: string | null;
}

export function SemrushChangesBlock({ projectId, domain = null }: SemrushChangesBlockProps) {
  const [kind, setKind] = useState<SemrushChangesKind>("keywords");
  const [change, setChange] = useState<ChangeFilter>("all");
  const changes = usePositionChanges(projectId, {
    kind,
    change: change === "all" ? null : change,
    domain,
    limit: 100,
  });
  const overview = useDomainOverview(projectId, domain ?? "", 12);
  const historyEnabled = Boolean(domain && domain.trim().length > 0);

  return (
    <section className="space-y-4" aria-labelledby="semrush-changes-title">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3
            id="semrush-changes-title"
            className="font-display text-sm font-semibold text-foreground"
          >
            Изменения позиций SemRush
          </h3>
          <p className="mt-0.5 text-[11px] text-muted-foreground">
            Новые, потерянные, выросшие и упавшие позиции по данным SemRush.
          </p>
        </div>
        <SegmentedControl<SemrushChangesKind>
          label="Что сравниваем"
          value={kind}
          onChange={setKind}
          options={KIND_OPTIONS}
        />
      </div>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,460px)]">
        <section className="panel overflow-hidden">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border px-5 py-4">
            <div className="space-y-2">
              <p className="text-sm font-medium text-foreground">
                {kind === "keywords" ? "Позиции ключей" : "Позиции страниц"}
              </p>
              <SegmentedControl<ChangeFilter>
                label="Тип изменения"
                value={change}
                onChange={setChange}
                options={CHANGE_OPTIONS}
              />
            </div>
            <Button
              type="button"
              size="sm"
              variant="secondary"
              onClick={changes.refresh}
              disabled={changes.isRefreshing || changes.isLoading}
              aria-label="Обновить изменения позиций"
            >
              {changes.isRefreshing ? (
                <Loader2 className="size-3.5 animate-spin" />
              ) : (
                <RefreshCw className="size-3.5" />
              )}
              Обновить
            </Button>
          </div>

          <div className="space-y-3 p-4">
            <div role="status" aria-live="polite" className="text-[11px] text-muted-foreground">
              {changes.isLoading ? "Загружаем изменения позиций…" : null}
            </div>
            {changes.error ? (
              <ErrorState error={changes.error} onRetry={() => void changes.refetch()} compact />
            ) : changes.isLoading ? (
              <div className="space-y-2">
                <Skeleton className="h-8 w-full" />
                <Skeleton className="h-8 w-full" />
                <Skeleton className="h-8 w-full" />
              </div>
            ) : changes.data ? (
              <>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="success" className="font-normal">
                    Новые: {changes.data.summary.new}
                  </Badge>
                  <Badge variant="danger" className="font-normal">
                    Потерянные: {changes.data.summary.lost}
                  </Badge>
                  <Badge variant="info" className="font-normal">
                    Выросли: {changes.data.summary.rise}
                  </Badge>
                  <Badge variant="warning" className="font-normal">
                    Упали: {changes.data.summary.fall}
                  </Badge>
                  <span className="ml-auto text-[11px] text-muted-foreground">
                    {semrushSourceLabel(changes.data.source)} от{" "}
                    {formatDateTime(changes.data.fetched_at)}
                  </span>
                </div>
                {changes.data.warnings.length > 0 ? (
                  <ul className="space-y-1 text-[11px] text-warning">
                    {changes.data.warnings.map((warning) => (
                      <li key={warning}>{warning}</li>
                    ))}
                  </ul>
                ) : null}
                {changes.data.items.length === 0 ? (
                  <EmptyState
                    icon={Activity}
                    title="Изменений нет"
                    description="SemRush не вернул изменений позиций для выбранного фильтра."
                    compact
                  />
                ) : (
                  <div className="overflow-x-auto">
                    <Table>
                      <TableHeader>
                        <TableRow className="hover:bg-transparent">
                          <TableHead>{kind === "keywords" ? "Ключ" : "URL"}</TableHead>
                          <TableHead>Позиция</TableHead>
                          <TableHead>Было</TableHead>
                          <TableHead>Изменение</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {changes.data.items.map((item, index) => (
                          <TableRow key={`${item.keyword ?? item.url ?? index}-${index}`}>
                            <TableCell className="min-w-[180px] text-[13px] text-foreground">
                              {kind === "keywords" ? item.keyword ?? "—" : item.url ?? "—"}
                              {kind === "keywords" && item.url ? (
                                <span
                                  className="mt-0.5 block max-w-[240px] truncate font-mono text-[10px] text-subtle"
                                  title={item.url}
                                >
                                  {item.url}
                                </span>
                              ) : null}
                            </TableCell>
                            <TableCell
                              className={cn(
                                "tabular-nums",
                                item.position === null ? "text-subtle" : "text-foreground",
                              )}
                            >
                              {item.position ?? "—"}
                            </TableCell>
                            <TableCell className="tabular-nums text-muted-foreground">
                              {item.position_previous ?? "—"}
                            </TableCell>
                            <TableCell>
                              <ChangeCell item={item} />
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                )}
              </>
            ) : null}
          </div>
        </section>

        <section className="panel overflow-hidden">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border px-5 py-4">
            <div>
              <p className="text-sm font-medium text-foreground">История обзора домена</p>
              <p className="mt-0.5 text-[11px] text-muted-foreground">
                {historyEnabled ? domain : "Домен сайта проекта не задан"}
              </p>
            </div>
            <Button
              type="button"
              size="sm"
              variant="secondary"
              onClick={overview.refresh}
              disabled={!historyEnabled || overview.isRefreshing || overview.isLoading}
              aria-label="Обновить историю домена"
            >
              {overview.isRefreshing ? (
                <Loader2 className="size-3.5 animate-spin" />
              ) : (
                <RefreshCw className="size-3.5" />
              )}
              Обновить
            </Button>
          </div>
          <div className="space-y-3 p-4">
            {!historyEnabled ? (
              <EmptyState
                icon={Activity}
                title="Нет домена для истории"
                description="Укажите адрес сайта в настройках проекта, чтобы видеть историю обзора домена."
                compact
              />
            ) : overview.error ? (
              <ErrorState error={overview.error} onRetry={() => void overview.refetch()} compact />
            ) : overview.isLoading ? (
              <Skeleton className="h-[240px] w-full rounded-xl" />
            ) : overview.data ? (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted-foreground">
                  <span>
                    {semrushSourceLabel(overview.data.source)} от{" "}
                    {formatDateTime(overview.data.fetched_at)}
                  </span>
                </div>
                {overview.data.warnings.length > 0 ? (
                  <ul className="space-y-1 text-[11px] text-warning">
                    {overview.data.warnings.map((warning) => (
                      <li key={warning}>{warning}</li>
                    ))}
                  </ul>
                ) : null}
                <DomainHistoryChart history={overview.data.history} />
              </>
            ) : null}
          </div>
        </section>
      </div>
    </section>
  );
}
