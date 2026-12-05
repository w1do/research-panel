import type { ColumnDef } from "@tanstack/react-table";
import { KeyRound } from "lucide-react";
import { useMemo } from "react";

import { DataTable } from "@/components/common/data-table";
import { EmptyState } from "@/components/common/empty-state";
import { Badge } from "@/components/ui/badge";
import type { KeywordUnion } from "@/api/types";
import { formatNumber, pluralRu } from "@/lib/format";

export function KeywordsTab({ keywords }: { keywords: KeywordUnion[] }) {
  const columns = useMemo<ColumnDef<KeywordUnion>[]>(
    () => [
      {
        accessorKey: "keyword",
        header: "Ключ",
        cell: ({ row }) => (
          <span className="text-[13px] text-foreground/90">{row.original.keyword}</span>
        ),
      },
      {
        accessorKey: "volume",
        header: "Частотность",
        cell: ({ row }) => (
          <span className="tabular-nums text-foreground/80">
            {row.original.volume === null ? "—" : formatNumber(row.original.volume)}
          </span>
        ),
      },
      {
        accessorKey: "competitors_count",
        header: "Конкурентов",
        cell: ({ row }) => (
          <span className="tabular-nums text-muted-foreground">
            {row.original.competitors_count}
          </span>
        ),
      },
      {
        accessorKey: "best_position",
        header: "Лучшая",
        cell: ({ row }) => (
          <span className="tabular-nums text-muted-foreground">
            {row.original.best_position ?? "—"}
          </span>
        ),
      },
      {
        accessorKey: "covered_by",
        header: "Покрывают",
        enableSorting: false,
        cell: ({ row }) =>
          row.original.covered_by.length > 0 ? (
            <div className="flex max-w-[360px] flex-wrap gap-1">
              {row.original.covered_by.map((cover) => (
                <Badge key={cover.domain} variant="outline" className="gap-1 font-normal">
                  {cover.domain}
                  {cover.position !== null ? (
                    <span className="text-[10px] tabular-nums text-muted-foreground">
                      #{cover.position}
                    </span>
                  ) : null}
                </Badge>
              ))}
            </div>
          ) : (
            <span className="text-[11px] text-muted-foreground/60">Никем</span>
          ),
      },
    ],
    [],
  );

  if (keywords.length === 0) {
    return (
      <EmptyState
        icon={KeyRound}
        title="Ключи не собраны"
        description="Keys.so и SemRush не вернули семантику либо источники были недоступны."
      />
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted-foreground">
        <span>
          {keywords.length} {pluralRu(keywords.length, ["ключ", "ключа", "ключей"])} в
          объединённой семантике конкурентов
        </span>
        <span>Сортировка по частотности</span>
      </div>
      <DataTable
        columns={columns}
        data={keywords}
        initialSorting={[{ id: "volume", desc: true }]}
        emptyMessage="Нет ключей."
      />
    </div>
  );
}
