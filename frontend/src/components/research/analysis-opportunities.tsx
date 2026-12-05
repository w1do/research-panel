import type { ColumnDef } from "@tanstack/react-table";
import { FileText, Sparkles } from "lucide-react";
import { useMemo, useState } from "react";

import { DataTable } from "@/components/common/data-table";
import { EmptyState } from "@/components/common/empty-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type { AnalysisIntent, AnalysisOpportunity } from "@/api/types";
import { formatNumber } from "@/lib/format";

import {
  formatPriorityScore,
  INTENT_LABELS,
  INTENT_VARIANTS,
  PRIORITY_LABELS,
  PRIORITY_VARIANTS,
} from "./analysis-labels";
import { KdBadge, SourceBadges } from "./analysis-metrics";
import { formatCpc } from "./analysis-sources";

interface AnalysisOpportunitiesProps {
  opportunities: AnalysisOpportunity[];
  onCreateBrief?: (keyword: string) => void;
}

export function AnalysisOpportunities({
  opportunities,
  onCreateBrief,
}: AnalysisOpportunitiesProps) {
  const [intent, setIntent] = useState<"all" | AnalysisIntent>("all");
  const [minVolume, setMinVolume] = useState("");

  const filtered = useMemo(() => {
    const minimum = minVolume.trim() === "" ? 0 : Number(minVolume);
    return opportunities.filter((item) => {
      if (intent !== "all" && item.intent !== intent) return false;
      if (Number.isFinite(minimum) && minimum > 0) {
        if (item.volume === null || item.volume < minimum) return false;
      }
      return true;
    });
  }, [opportunities, intent, minVolume]);

  const columns = useMemo<ColumnDef<AnalysisOpportunity>[]>(
    () => [
      {
        accessorKey: "keyword",
        header: "Ключ",
        cell: ({ row }) => (
          <div className="min-w-0 max-w-[280px]">
            <p className="truncate text-[13px] font-medium text-foreground/90">
              {row.original.keyword}
            </p>
            <p
              className="mt-0.5 line-clamp-2 text-[10px] leading-relaxed text-muted-foreground/70"
              title={row.original.reason}
            >
              {row.original.reason}
            </p>
            <div className="mt-1">
              <SourceBadges sources={row.original.sources} />
            </div>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="mt-1 h-6 gap-1 px-1.5 text-[10px] text-primary"
              onClick={() => onCreateBrief?.(row.original.keyword)}
              disabled={!onCreateBrief}
              aria-label={`Бриф: ${row.original.keyword}`}
            >
              <FileText className="size-3" />
              Бриф
            </Button>
          </div>
        ),
      },
      {
        accessorKey: "volume",
        header: "Объём",
        cell: ({ row }) => (
          <span className="tabular-nums text-foreground/80">
            {row.original.volume === null ? "—" : formatNumber(row.original.volume)}
          </span>
        ),
      },
      {
        accessorKey: "difficulty",
        header: "Kd",
        cell: ({ row }) => <KdBadge value={row.original.difficulty} />,
      },
      {
        accessorKey: "cpc",
        header: "CPC",
        cell: ({ row }) => (
          <span className="tabular-nums text-muted-foreground">
            {formatCpc(row.original.cpc)}
          </span>
        ),
      },
      {
        accessorKey: "intent",
        header: "Интент",
        cell: ({ row }) => (
          <Badge variant={INTENT_VARIANTS[row.original.intent]} className="font-normal">
            {INTENT_LABELS[row.original.intent]}
          </Badge>
        ),
      },
      {
        accessorKey: "priority_score",
        header: "Приоритет",
        cell: ({ row }) => (
          <div className="flex items-center gap-1.5">
            <Badge variant={PRIORITY_VARIANTS[row.original.priority]} className="font-normal">
              {PRIORITY_LABELS[row.original.priority]}
            </Badge>
            <span className="text-[11px] tabular-nums text-muted-foreground">
              {formatPriorityScore(row.original.priority_score)}
            </span>
          </div>
        ),
      },
    ],
    [onCreateBrief],
  );

  if (opportunities.length === 0) {
    return (
      <EmptyState
        icon={Sparkles}
        title="Свободный спрос не найден"
        description="Все ключи со спросом уже покрыты конкурентами, выдачей или вашим сайтом."
        compact
      />
    );
  }

  return (
    <div className="space-y-3">
      <div className="grid gap-3 rounded-xl border border-white/[0.06] bg-white/[0.015] px-3 py-3 sm:grid-cols-[1fr_auto] sm:items-end">
        <div className="space-y-1.5">
          <span className="block text-[10px] uppercase tracking-[0.14em] text-muted-foreground/60">
            Интент
          </span>
          <Select value={intent} onValueChange={(value) => setIntent(value as "all" | AnalysisIntent)}>
            <SelectTrigger className="h-8 w-full sm:w-44" aria-label="Фильтр свободного спроса по интенту">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">Все интенты</SelectItem>
              {(Object.keys(INTENT_LABELS) as AnalysisIntent[]).map((value) => (
                <SelectItem key={value} value={value}>
                  {INTENT_LABELS[value]}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="space-y-1.5">
          <span className="block text-[10px] uppercase tracking-[0.14em] text-muted-foreground/60">
            Минимальный объём
          </span>
          <Input
            type="number"
            min={0}
            value={minVolume}
            onChange={(event) => setMinVolume(event.target.value)}
            placeholder="от 0"
            aria-label="Минимальный объём"
            className="h-8 w-full tabular-nums sm:w-36"
          />
        </div>
      </div>

      <div className="flex items-center justify-between gap-2 text-[11px] text-muted-foreground">
        <span>
          Найдено: {filtered.length} из {opportunities.length}
        </span>
        <span>Сортировка по приоритету</span>
      </div>

      <DataTable
        columns={columns}
        data={filtered}
        initialSorting={[{ id: "priority_score", desc: true }]}
        emptyMessage="Нет ключей под выбранные фильтры."
      />
    </div>
  );
}
