import type { ColumnDef } from "@tanstack/react-table";
import { Compass } from "lucide-react";
import { useMemo, useState } from "react";

import { DataTable } from "@/components/common/data-table";
import { EmptyState } from "@/components/common/empty-state";
import { Badge } from "@/components/ui/badge";
import type { MissedKeyword, MissedKeywordKind } from "@/api/types";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

const SOURCE_VARIANTS: Record<string, "info" | "violet" | "warning"> = {
  keysso: "info",
  semrush: "violet",
  serpapi: "warning",
};

const SOURCE_LABELS: Record<string, string> = {
  keysso: "Keys.so",
  semrush: "SemRush",
  serpapi: "SerpAPI",
};

const KIND_LABELS: Record<MissedKeywordKind, string> = {
  missed: "Упущенный",
  tail: "Хвост",
  gap: "Гэп",
};

const KIND_VARIANTS: Record<MissedKeywordKind, "warning" | "secondary" | "violet"> = {
  missed: "warning",
  tail: "secondary",
  gap: "violet",
};

type FilterValue = "all" | MissedKeywordKind;

export function MissedTab({ items }: { items: MissedKeyword[] }) {
  const [filter, setFilter] = useState<FilterValue>("all");

  const counts = useMemo(
    () => ({
      all: items.length,
      missed: items.filter((item) => item.kind === "missed").length,
      tail: items.filter((item) => item.kind === "tail").length,
      gap: items.filter((item) => item.kind === "gap").length,
    }),
    [items],
  );

  const filters: { value: FilterValue; label: string }[] = [
    { value: "all", label: "Все" },
    { value: "missed", label: "Упущенные" },
    { value: "tail", label: "Хвосты" },
    { value: "gap", label: "Гэпы" },
  ];

  const filtered = filter === "all" ? items : items.filter((item) => item.kind === filter);

  const columns = useMemo<ColumnDef<MissedKeyword>[]>(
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
        accessorKey: "source",
        header: "Источник",
        cell: ({ row }) => (
          <Badge
            variant={SOURCE_VARIANTS[row.original.source] ?? "secondary"}
            className="font-normal"
          >
            {SOURCE_LABELS[row.original.source] ?? row.original.source}
          </Badge>
        ),
      },
      {
        accessorKey: "covered_by",
        header: "Покрыт",
        enableSorting: false,
        cell: ({ row }) =>
          row.original.covered_by.length > 0 ? (
            <div className="flex flex-wrap gap-1">
              {row.original.covered_by.map((domain) => (
                <span
                  key={domain}
                  className="rounded border border-white/[0.07] bg-white/[0.02] px-1.5 py-0.5 text-[10px] text-muted-foreground"
                >
                  {domain}
                </span>
              ))}
            </div>
          ) : (
            <span className="text-[11px] text-muted-foreground/60">Никем</span>
          ),
      },
      {
        accessorKey: "kind",
        header: "Тип",
        cell: ({ row }) => (
          <Badge variant={KIND_VARIANTS[row.original.kind]} className="font-normal">
            {KIND_LABELS[row.original.kind]}
          </Badge>
        ),
      },
    ],
    [],
  );

  if (items.length === 0) {
    return (
      <EmptyState
        icon={Compass}
        title="Упущенных ключей нет"
        description="Семантика конкурентов не выявила запросов вне покрытия либо источники не вернули данные."
      />
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        {filters.map((item) => (
          <button
            key={item.value}
            type="button"
            onClick={() => setFilter(item.value)}
            aria-pressed={filter === item.value}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-[11px] font-medium transition-colors",
              filter === item.value
                ? "border-primary/30 bg-primary/10 text-primary"
                : "border-white/[0.07] bg-white/[0.02] text-muted-foreground hover:text-foreground",
            )}
          >
            {item.label}
            <span className="tabular-nums opacity-70">{counts[item.value]}</span>
          </button>
        ))}
        <span className="ml-auto text-[11px] text-muted-foreground">
          Сортировка по частотности
        </span>
      </div>
      <DataTable
        columns={columns}
        data={filtered}
        initialSorting={[{ id: "volume", desc: true }]}
        emptyMessage="Нет ключей этого типа."
      />
    </div>
  );
}
