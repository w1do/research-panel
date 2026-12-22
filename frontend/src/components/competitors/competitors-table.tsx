import type { ColumnDef } from "@tanstack/react-table";
import { ArrowUpRight, BarChart3, Globe2, Trash2 } from "lucide-react";
import { useMemo } from "react";

import { DataTable } from "@/components/common/data-table";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { Competitor } from "@/api/types";
import { formatDateTime } from "@/lib/format";

interface CompetitorsTableProps {
  competitors: Competitor[];
  onDelete: (competitor: Competitor) => void;
  onInspect?: (competitor: Competitor) => void;
}

export function CompetitorsTable({ competitors, onDelete, onInspect }: CompetitorsTableProps) {
  const columns = useMemo<ColumnDef<Competitor>[]>(
    () => [
      {
        accessorKey: "domain",
        header: "Домен",
        cell: ({ row }) => {
          const competitor = row.original;
          return (
            <div className="min-w-0">
              <a
                href={competitor.url}
                target="_blank"
                rel="noreferrer noopener"
                className="group inline-flex max-w-[220px] items-center gap-1.5 font-medium text-foreground transition-colors hover:text-primary"
                title={competitor.url}
              >
                <Globe2 className="size-3.5 shrink-0 text-subtle" />
                <span className="truncate">{competitor.domain || competitor.url}</span>
                <ArrowUpRight className="size-3 shrink-0 text-subtle transition-colors group-hover:text-primary" />
              </a>
              <p
                className="mt-0.5 max-w-[240px] truncate font-mono text-[10px] text-subtle"
                title={competitor.url}
              >
                {competitor.url}
              </p>
              {competitor.best_url ? (
                <a
                  href={competitor.best_url}
                  target="_blank"
                  rel="noreferrer noopener"
                  className="mt-0.5 block max-w-[240px] truncate text-[10px] text-primary/80 hover:underline"
                  title={competitor.best_url}
                >
                  {competitor.best_url}
                </a>
              ) : null}
            </div>
          );
        },
      },
      {
        accessorKey: "is_valid",
        header: "Статус",
        cell: ({ row }) => {
          const competitor = row.original;
          return competitor.is_valid ? (
            <Badge variant="success">Валиден</Badge>
          ) : (
            <div className="flex items-center gap-2">
              <Badge variant="danger">Ошибка</Badge>
              {competitor.error ? (
                <span
                  className="max-w-[180px] truncate text-[11px] text-muted-foreground"
                  title={competitor.error}
                >
                  {competitor.error}
                </span>
              ) : null}
            </div>
          );
        },
      },
      {
        accessorKey: "source",
        header: "Источник",
        cell: ({ row }) => {
          const labels = {
            manual: "Вручную",
            serp: "Из подбора",
            auto: "Добавлен автоматически",
          } as const;
          const variants = {
            manual: "outline",
            serp: "info",
            auto: "success",
          } as const;
          return (
            <Badge variant={variants[row.original.source]} className="font-normal">
              {labels[row.original.source] ?? row.original.source}
            </Badge>
          );
        },
      },
      {
        accessorKey: "score",
        header: "Score",
        cell: ({ row }) => (
          <span className="text-xs tabular-nums text-muted-foreground">
            {row.original.score === null ? "—" : `${Math.round(row.original.score * 100)}%`}
          </span>
        ),
      },
      {
        accessorKey: "created_at",
        header: "Добавлен",
        cell: ({ row }) => (
          <span className="whitespace-nowrap text-xs text-muted-foreground">
            {formatDateTime(row.original.created_at)}
          </span>
        ),
      },
      {
        id: "actions",
        header: "",
        enableSorting: false,
        cell: ({ row }) => (
          <div className="flex justify-end gap-1">
            {onInspect ? (
              <Button
                variant="ghost"
                size="icon"
                className="size-8 text-subtle hover:text-primary"
                onClick={() => onInspect(row.original)}
                aria-label={`Обзор SemRush: ${row.original.domain}`}
                title="Обзор SemRush"
              >
                <BarChart3 />
              </Button>
            ) : null}
            <Button
              variant="ghost"
              size="icon"
              className="size-8 text-subtle hover:text-destructive"
              onClick={() => onDelete(row.original)}
              aria-label={`Удалить конкурента ${row.original.domain}`}
            >
              <Trash2 />
            </Button>
          </div>
        ),
      },
    ],
    [onDelete, onInspect],
  );

  return (
    <DataTable
      columns={columns}
      data={competitors}
      initialSorting={[{ id: "domain", desc: false }]}
      emptyMessage="Список пуст — добавьте ссылки в панели слева."
    />
  );
}
