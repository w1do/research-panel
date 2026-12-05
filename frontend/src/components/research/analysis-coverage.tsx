import { Grid3X3 } from "lucide-react";

import { EmptyState } from "@/components/common/empty-state";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { AnalysisCoverageMatrix } from "@/api/types";
import { cn } from "@/lib/utils";

function positionCellClass(position: number | null): string {
  if (position === null) return "text-muted-foreground/30";
  if (position <= 3) return "bg-success/10 text-success border-success/20";
  if (position <= 10) return "bg-primary/10 text-primary border-primary/20";
  if (position <= 20) return "bg-warning/10 text-warning border-warning/20";
  return "text-muted-foreground";
}

function PositionBadge({ position }: { position: number | null }) {
  if (position === null) return <span className="text-muted-foreground/30">—</span>;
  return (
    <span
      className={cn(
        "inline-flex min-w-8 items-center justify-center rounded-md border border-transparent px-1.5 py-0.5 text-[11px] font-medium tabular-nums",
        positionCellClass(position),
      )}
    >
      {position}
    </span>
  );
}

export function AnalysisCoverage({ matrix }: { matrix: AnalysisCoverageMatrix }) {
  const domains = matrix.own_domain
    ? [matrix.own_domain, ...matrix.domains.filter((domain) => domain !== matrix.own_domain)]
    : matrix.domains;

  if (matrix.rows.length === 0 || domains.length === 0) {
    return (
      <EmptyState
        icon={Grid3X3}
        title="Матрица покрытия пуста"
        description="Нет ключей или доменов для сравнения позиций."
        compact
      />
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
        <span>{matrix.rows.length} ключей</span>
        <span>·</span>
        <span>{domains.length} доменов</span>
        {!matrix.own_domain ? (
          <>
            <span>·</span>
            <span className="text-warning">сайт проекта не задан — колонка «наш сайт» скрыта</span>
          </>
        ) : null}
        <div className="ml-auto flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1">
            <span className="size-2 rounded-sm bg-success/70" />1–3
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="size-2 rounded-sm bg-primary/70" />4–10
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="size-2 rounded-sm bg-warning/70" />11–20
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="size-2 rounded-sm bg-white/15" />нет
          </span>
        </div>
      </div>

      <div className="overflow-x-auto rounded-xl border border-white/[0.07]">
        <Table className="min-w-[720px]">
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead className="sticky left-0 z-10 min-w-[240px] bg-[#080d17]">
                Ключ
              </TableHead>
              {domains.map((domain) => {
                const isOwn = domain === matrix.own_domain;
                return (
                  <TableHead
                    key={domain}
                    className={cn(
                      "whitespace-nowrap text-center",
                      isOwn && "bg-primary/[0.06] text-primary",
                    )}
                  >
                    <span className="inline-flex items-center gap-1">
                      {domain}
                      {isOwn ? <span className="size-1.5 rounded-full bg-primary" /> : null}
                    </span>
                  </TableHead>
                );
              })}
            </TableRow>
          </TableHeader>
          <TableBody>
            {matrix.rows.map((row) => (
              <TableRow key={row.keyword}>
                <TableCell className="sticky left-0 z-10 bg-[#080d17]">
                  <span className="text-[13px] text-foreground/90">{row.keyword}</span>
                </TableCell>
                {domains.map((domain) => {
                  const isOwn = domain === matrix.own_domain;
                  return (
                    <TableCell
                      key={domain}
                      className={cn("text-center", isOwn && "bg-primary/[0.04]")}
                    >
                      <PositionBadge position={row.positions[domain] ?? null} />
                    </TableCell>
                  );
                })}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}
