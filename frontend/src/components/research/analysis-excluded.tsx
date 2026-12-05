import type { ColumnDef } from "@tanstack/react-table";
import { FilterX } from "lucide-react";
import { useMemo } from "react";

import { DataTable } from "@/components/common/data-table";
import { EmptyState } from "@/components/common/empty-state";
import { Badge } from "@/components/ui/badge";
import type { AnalysisExcludedKeyword, AnalysisExcludedReason } from "@/api/types";
import { formatNumber } from "@/lib/format";

import { EXCLUDED_REASON_HINTS, EXCLUDED_REASON_LABELS } from "./analysis-labels";

const REASON_VARIANTS: Record<AnalysisExcludedReason, "secondary" | "warning" | "violet"> = {
  off_topic: "secondary",
  navigational_brand: "violet",
  single_competitor_noise: "warning",
  ambiguous_stem: "warning",
};

interface AnalysisExcludedProps {
  items: AnalysisExcludedKeyword[];
  excludedByReason?: Record<AnalysisExcludedReason, number> | null;
}

export function AnalysisExcluded({ items, excludedByReason }: AnalysisExcludedProps) {
  const counts = useMemo(() => {
    if (excludedByReason) {
      return (Object.keys(EXCLUDED_REASON_LABELS) as AnalysisExcludedReason[]).map(
        (reason) => [reason, excludedByReason[reason] ?? 0] as const,
      );
    }
    const result = new Map<AnalysisExcludedReason, number>();
    for (const item of items) result.set(item.reason, (result.get(item.reason) ?? 0) + 1);
    return [...result.entries()];
  }, [items, excludedByReason]);

  const total = excludedByReason
    ? Object.values(excludedByReason).reduce((sum, count) => sum + count, 0)
    : items.length;

  const columns = useMemo<ColumnDef<AnalysisExcludedKeyword>[]>(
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
        accessorKey: "reason",
        header: "Причина",
        cell: ({ row }) => (
          <Badge variant={REASON_VARIANTS[row.original.reason]} className="font-normal">
            {EXCLUDED_REASON_LABELS[row.original.reason]}
          </Badge>
        ),
      },
    ],
    [],
  );

  if (items.length === 0 && total === 0) {
    return (
      <EmptyState
        icon={FilterX}
        title="Ничего не отсеяно"
        description="Все собранные ключи прошли проверку релевантности."
        compact
      />
    );
  }

  return (
    <div className="space-y-3">
      <div className="rounded-xl border border-white/[0.06] bg-white/[0.015] px-3.5 py-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-xs font-medium text-foreground">Почему эти ключи не вошли в анализ</p>
          {items.length < total ? (
            <span className="text-[10px] tabular-nums text-muted-foreground">
              показано {items.length} из {total}
            </span>
          ) : null}
        </div>
        <div className="mt-2 flex flex-wrap gap-1.5">
          {counts.map(([reason, count]) => (
            <Badge key={reason} variant={REASON_VARIANTS[reason]} className="font-normal">
              {EXCLUDED_REASON_LABELS[reason]}
              <span className="tabular-nums">{count}</span>
            </Badge>
          ))}
        </div>
        <ul className="mt-2 space-y-0.5 text-[11px] leading-relaxed text-muted-foreground">
          {Object.entries(EXCLUDED_REASON_HINTS).map(([reason, hint]) => (
            <li key={reason}>
              <span className="text-foreground/75">
                «{EXCLUDED_REASON_LABELS[reason as AnalysisExcludedReason]}»
              </span>{" "}
              — {hint}
            </li>
          ))}
        </ul>
      </div>
      <DataTable columns={columns} data={items} emptyMessage="Нет отсеянных ключей." />
    </div>
  );
}
