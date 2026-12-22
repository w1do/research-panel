import type { ColumnDef } from "@tanstack/react-table";
import { ExternalLink, ShieldAlert } from "lucide-react";
import { useMemo, useState } from "react";

import { DataTable } from "@/components/common/data-table";
import { EmptyState } from "@/components/common/empty-state";
import { Badge } from "@/components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import type {
  AnalysisGap,
  AnalysisGapType,
  AnalysisIntent,
  AnalysisKeyword,
  AnalysisPriority,
} from "@/api/types";
import { formatNumber } from "@/lib/format";

import { AnalysisFilterChip } from "./analysis-filter-chip";
import { KdBadge } from "./analysis-metrics";
import { IntentBadges } from "./semrush-insights";
import {
  formatPriorityScore,
  GAP_TYPE_LABELS,
  GAP_TYPE_VARIANTS,
  INTENT_LABELS,
  INTENT_VARIANTS,
  PRIORITY_LABELS,
  PRIORITY_VARIANTS,
} from "./analysis-labels";

type PriorityFilter = "all" | AnalysisPriority;
type GapTypeFilter = "all" | AnalysisGapType;
type IntentFilter = "all" | AnalysisIntent;

const PRIORITY_OPTIONS: { value: PriorityFilter; label: string }[] = [
  { value: "all", label: "Все" },
  { value: "high", label: "Высокий" },
  { value: "medium", label: "Средний" },
  { value: "low", label: "Низкий" },
];

const GAP_TYPE_OPTIONS: { value: GapTypeFilter; label: string }[] = [
  { value: "all", label: "Все типы" },
  { value: "missing", label: "Нет в выдаче" },
  { value: "weak", label: "Слабая позиция" },
  { value: "strong", label: "Ниже лидера" },
];

const SOURCE_LABELS: Record<string, string> = {
  snapshot: "Снимок",
  semrush_gap: "SemRush Gap",
};

interface AnalysisGapsProps {
  gaps: AnalysisGap[];
  keywords: AnalysisKeyword[];
}

export function AnalysisGaps({ gaps, keywords }: AnalysisGapsProps) {
  const [priority, setPriority] = useState<PriorityFilter>("all");
  const [gapType, setGapType] = useState<GapTypeFilter>("all");
  const [intent, setIntent] = useState<IntentFilter>("all");

  const intentByKeyword = useMemo(
    () => new Map(keywords.map((item) => [item.keyword, item.intent])),
    [keywords],
  );

  const filtered = useMemo(
    () =>
      gaps.filter((gap) => {
        if (priority !== "all" && gap.priority !== priority) return false;
        if (gapType !== "all" && gap.gap_type !== gapType) return false;
        if (intent !== "all") {
          const intents = gap.intents ?? [];
          const matches =
            intents.length > 0
              ? intents.includes(intent)
              : intentByKeyword.get(gap.keyword) === intent;
          if (!matches) return false;
        }
        return true;
      }),
    [gaps, priority, gapType, intent, intentByKeyword],
  );

  const columns = useMemo<ColumnDef<AnalysisGap>[]>(
    () => [
      {
        accessorKey: "keyword",
        header: "Ключ",
        cell: ({ row }) => (
          <div className="min-w-0 max-w-[280px]">
            <p className="truncate text-[13px] font-medium text-foreground">
              {row.original.keyword}
            </p>
            <p
              className="mt-0.5 line-clamp-2 text-[10px] leading-relaxed text-subtle"
              title={row.original.reason}
            >
              {row.original.reason}
            </p>
          </div>
        ),
      },
      {
        accessorKey: "volume",
        header: "Частотность",
        cell: ({ row }) => (
          <span className="tabular-nums text-foreground">
            {row.original.volume === null ? "—" : formatNumber(row.original.volume)}
          </span>
        ),
      },
      {
        accessorKey: "keyword_difficulty",
        header: "Kd",
        cell: ({ row }) => <KdBadge value={row.original.keyword_difficulty} />,
      },
      {
        id: "severity",
        header: "Разрыв",
        enableSorting: false,
        accessorFn: (row) => row.gap_type,
        cell: ({ row }) => (
          <Badge variant={GAP_TYPE_VARIANTS[row.original.gap_type]} className="font-normal">
            {GAP_TYPE_LABELS[row.original.gap_type]}
          </Badge>
        ),
      },
      {
        id: "intent",
        header: "Интент",
        enableSorting: false,
        accessorFn: (row) => intentByKeyword.get(row.keyword) ?? "",
        cell: ({ row }) => {
          const intents = row.original.intents ?? [];
          if (intents.length > 0) {
            return <IntentBadges intents={intents} />;
          }
          const value = intentByKeyword.get(row.original.keyword);
          return value ? (
            <Badge variant={INTENT_VARIANTS[value]} className="font-normal">
              {INTENT_LABELS[value]}
            </Badge>
          ) : (
            <span className="text-subtle">—</span>
          );
        },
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
      {
        accessorKey: "own_position",
        header: "Наш сайт",
        cell: ({ row }) => (
          <span className="tabular-nums text-muted-foreground">
            {row.original.own_position ?? "—"}
          </span>
        ),
      },
      {
        accessorKey: "best_competitor_position",
        header: "Лидер",
        cell: ({ row }) => (
          <span className="tabular-nums text-muted-foreground">
            {row.original.best_competitor_position ?? "—"}
          </span>
        ),
      },
      {
        accessorKey: "competitors_in_top",
        header: "В топе",
        cell: ({ row }) => (
          <span className="tabular-nums text-muted-foreground">
            {row.original.competitors_in_top}
          </span>
        ),
      },
      {
        id: "covered_by",
        header: "Покрывают",
        enableSorting: false,
        cell: ({ row }) => (
          <div className="flex max-w-[220px] flex-wrap gap-1">
            {row.original.covered_by.map((domain) => (
              <span
                key={domain}
                className="rounded border border-border bg-surface-2 px-1.5 py-0.5 text-[10px] text-muted-foreground"
              >
                {domain}
              </span>
            ))}
          </div>
        ),
      },
      {
        id: "urls",
        header: "URL",
        enableSorting: false,
        cell: ({ row }) => {
          const { own_url: ownUrl, competitor_url: competitorUrl } = row.original;
          if (!ownUrl && !competitorUrl) {
            return <span className="text-subtle">—</span>;
          }
          return (
            <div className="flex max-w-[220px] flex-col gap-1">
              {competitorUrl ? (
                <a
                  href={competitorUrl}
                  target="_blank"
                  rel="noreferrer noopener"
                  className="inline-flex items-center gap-1 truncate font-mono text-[10px] text-primary hover:underline"
                  title={`Конкурент: ${competitorUrl}`}
                >
                  <span className="truncate">{competitorUrl}</span>
                  <ExternalLink className="size-3 shrink-0" aria-hidden />
                </a>
              ) : null}
              {ownUrl ? (
                <a
                  href={ownUrl}
                  target="_blank"
                  rel="noreferrer noopener"
                  className="inline-flex items-center gap-1 truncate font-mono text-[10px] text-muted-foreground hover:underline"
                  title={`Наш сайт: ${ownUrl}`}
                >
                  <span className="truncate">{ownUrl}</span>
                  <ExternalLink className="size-3 shrink-0" aria-hidden />
                </a>
              ) : null}
            </div>
          );
        },
      },
      {
        id: "source",
        header: "Источник",
        enableSorting: false,
        accessorFn: (row) => row.source ?? "snapshot",
        cell: ({ row }) => {
          const source = row.original.source ?? "snapshot";
          return (
            <Badge
              variant={source === "semrush_gap" ? "info" : "outline"}
              className="font-normal"
            >
              {SOURCE_LABELS[source] ?? source}
            </Badge>
          );
        },
      },
    ],
    [intentByKeyword],
  );

  if (gaps.length === 0) {
    return (
      <EmptyState
        icon={ShieldAlert}
        title="Разрывов нет"
        description="Конкуренты не обгоняют ваш сайт по собранным ключам или данных пока недостаточно."
        compact
      />
    );
  }

  return (
    <div className="space-y-3">
      <div className="grid gap-3 rounded-xl border border-border bg-surface-2 px-3 py-3 sm:grid-cols-2 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)_auto]">
        <div className="space-y-1.5">
          <span className="block text-[10px] text-subtle">
            Приоритет
          </span>
          <div className="flex flex-wrap items-center gap-1.5">
            {PRIORITY_OPTIONS.map((option) => (
              <AnalysisFilterChip
                key={option.value}
                active={priority === option.value}
                onClick={() => setPriority(option.value)}
              >
                {option.label}
              </AnalysisFilterChip>
            ))}
          </div>
        </div>
        <div className="space-y-1.5">
          <span className="block text-[10px] text-subtle">
            Разрыв
          </span>
          <div className="flex flex-wrap items-center gap-1.5">
            {GAP_TYPE_OPTIONS.map((option) => (
              <AnalysisFilterChip
                key={option.value}
                active={gapType === option.value}
                onClick={() => setGapType(option.value)}
              >
                {option.label}
              </AnalysisFilterChip>
            ))}
          </div>
        </div>
        <div className="space-y-1.5">
          <span className="block text-[10px] text-subtle">
            Интент
          </span>
          <Select value={intent} onValueChange={(value) => setIntent(value as IntentFilter)}>
            <SelectTrigger className="h-8 w-full sm:w-44" aria-label="Фильтр разрывов по интенту">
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
      </div>
      <div className="flex items-center justify-between gap-2 text-[11px] text-muted-foreground">
        <span>
          Найдено разрывов: {filtered.length} из {gaps.length}
        </span>
        <span>Сортировка по приоритету</span>
      </div>
      <DataTable
        columns={columns}
        data={filtered}
        initialSorting={[{ id: "priority_score", desc: true }]}
        emptyMessage="Нет разрывов под выбранные фильтры."
      />
    </div>
  );
}
