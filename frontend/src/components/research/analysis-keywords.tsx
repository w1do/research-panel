import type { ColumnDef } from "@tanstack/react-table";
import { ChevronDown, KeyRound, Search } from "lucide-react";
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
import type { AnalysisIntent, AnalysisKeyword, AnalysisPriority } from "@/api/types";
import { formatNumber } from "@/lib/format";

import { AnalysisFilterChip } from "./analysis-filter-chip";
import { KdBadge, SourceBadges } from "./analysis-metrics";
import { formatCpc } from "./analysis-sources";
import { IntentBadges, SerpFeatureBadges, TrendBars } from "./semrush-insights";
import {
  formatPriorityScore,
  INTENT_LABELS,
  INTENT_VARIANTS,
  PRIORITY_LABELS,
  PRIORITY_VARIANTS,
} from "./analysis-labels";

type PriorityFilter = "all" | AnalysisPriority;
type IntentFilter = "all" | AnalysisIntent;

const PRIORITY_OPTIONS: { value: PriorityFilter; label: string }[] = [
  { value: "all", label: "Все" },
  { value: "high", label: "Высокий" },
  { value: "medium", label: "Средний" },
  { value: "low", label: "Низкий" },
];

function positionTone(position: number | null): string {
  if (position === null) return "text-subtle";
  if (position <= 3) return "text-success";
  if (position <= 10) return "text-primary";
  if (position <= 20) return "text-warning";
  return "text-muted-foreground";
}

export function AnalysisKeywords({ keywords }: { keywords: AnalysisKeyword[] }) {
  const [priority, setPriority] = useState<PriorityFilter>("all");
  const [intent, setIntent] = useState<IntentFilter>("all");
  const [longTailOnly, setLongTailOnly] = useState(false);
  const [relevantOnly, setRelevantOnly] = useState(true);
  const [adjacentOnly, setAdjacentOnly] = useState(false);
  const [search, setSearch] = useState("");
  const [expanded, setExpanded] = useState<string | null>(null);

  const filtered = useMemo(() => {
    const query = search.trim().toLocaleLowerCase("ru-RU");
    return keywords.filter((item) => {
      if (priority !== "all" && item.priority !== priority) return false;
      if (intent !== "all") {
        const intents = item.intents ?? [];
        const matches = intents.length > 0 ? intents.includes(intent) : item.intent === intent;
        if (!matches) return false;
      }
      if (longTailOnly && !item.is_long_tail) return false;
      if (relevantOnly && item.is_relevant === false) return false;
      if (adjacentOnly && item.topic_fit !== "adjacent") return false;
      if (query && !item.keyword.toLocaleLowerCase("ru-RU").includes(query)) return false;
      return true;
    });
  }, [keywords, priority, intent, longTailOnly, relevantOnly, adjacentOnly, search]);

  const columns = useMemo<ColumnDef<AnalysisKeyword>[]>(
    () => [
      {
        accessorKey: "keyword",
        header: "Ключ",
        cell: ({ row }) => (
          <div className="max-w-[300px]">
            <div className="flex items-center gap-1.5">
              <span className="truncate text-[13px] text-foreground">{row.original.keyword}</span>
              {row.original.topic_fit === "adjacent" ? (
                <Badge variant="warning" className="shrink-0 px-1.5 py-0 text-[9px] font-normal">
                  смежный
                </Badge>
              ) : null}
              {row.original.is_long_tail ? (
                <Badge variant="outline" className="shrink-0 px-1.5 py-0 text-[9px] font-normal">
                  long tail
                </Badge>
              ) : null}
            </div>
            <div className="mt-1">
              <SourceBadges sources={row.original.sources} />
            </div>
            <div className="mt-1">
              <SerpFeatureBadges features={row.original.serp_features} max={3} />
            </div>
          </div>
        ),
      },
      {
        accessorKey: "volume",
        header: "Объём",
        cell: ({ row }) => (
          <span className="tabular-nums text-foreground">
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
        id: "trends",
        header: "Тренд",
        enableSorting: false,
        accessorFn: (row) => row.trends?.length ?? 0,
        cell: ({ row }) => <TrendBars trends={row.original.trends} />,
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
        id: "intents",
        header: "Интенты",
        enableSorting: false,
        accessorFn: (row) => row.intents?.join(",") ?? "",
        cell: ({ row }) => <IntentBadges intents={row.original.intents} />,
      },
      {
        accessorKey: "relevance",
        header: "Релевантность",
        cell: ({ row }) => {
          const relevance = row.original.relevance;
          if (relevance === undefined) {
            return <span className="text-subtle">—</span>;
          }
          const isRelevant = row.original.is_relevant !== false;
          return (
            <div className="flex items-center gap-1.5">
              <span className="w-9 text-right text-[11px] tabular-nums text-muted-foreground">
                {Math.round(relevance * 100)}%
              </span>
              <Badge variant={isRelevant ? "success" : "secondary"} className="px-1.5 py-0 text-[9px] font-normal">
                {isRelevant ? "релевантный" : "отсеян"}
              </Badge>
            </div>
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
        accessorKey: "competitors_count",
        header: "Конкуренты",
        cell: ({ row }) => (
          <span className="tabular-nums text-muted-foreground">
            {row.original.competitors_count}
          </span>
        ),
      },
      {
        accessorKey: "own_position",
        header: "Наш сайт",
        cell: ({ row }) => (
          <div className="flex flex-col">
            <span className={`tabular-nums ${positionTone(row.original.own_position)}`}>
              {row.original.own_position ?? "—"}
            </span>
            {row.original.position_previous !== null &&
            row.original.position_previous !== undefined ? (
              <span className="text-[10px] tabular-nums text-subtle">
                было {row.original.position_previous}
              </span>
            ) : null}
          </div>
        ),
      },
      {
        accessorKey: "traffic",
        header: "Трафик",
        cell: ({ row }) => (
          <span className="tabular-nums text-muted-foreground">
            {row.original.traffic === null || row.original.traffic === undefined
              ? "—"
              : formatNumber(row.original.traffic)}
          </span>
        ),
      },
      {
        id: "coverage",
        header: "",
        enableSorting: false,
        cell: ({ row }) => {
          const isOpen = expanded === row.original.keyword;
          return (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="h-7 gap-1 px-2 text-[11px] text-muted-foreground"
              onClick={() => setExpanded(isOpen ? null : row.original.keyword)}
              aria-expanded={isOpen}
              aria-label={`Покрытие: ${row.original.keyword}`}
            >
              Покрытие
              <Badge variant="outline" className="px-1 py-0 text-[9px] font-normal">
                {Object.keys(row.original.coverage).length}
              </Badge>
              <ChevronDown
                className={`size-3 transition-transform ${isOpen ? "rotate-180" : ""}`}
              />
            </Button>
          );
        },
      },
    ],
    [expanded],
  );

  if (keywords.length === 0) {
    return (
      <EmptyState
        icon={KeyRound}
        title="Ключи не собраны"
        description="Анализ появится, когда источники вернут семантику по проекту."
        compact
      />
    );
  }

  return (
    <div className="space-y-3">
      <div className="space-y-2 rounded-xl border border-border bg-surface-2 px-3 py-3">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-[10px] text-subtle">
            Приоритет
          </span>
          {PRIORITY_OPTIONS.map((option) => (
            <AnalysisFilterChip
              key={option.value}
              active={priority === option.value}
              onClick={() => setPriority(option.value)}
            >
              {option.label}
            </AnalysisFilterChip>
          ))}
          <span className="mx-1 h-3 w-px bg-surface-3" />
          <AnalysisFilterChip active={longTailOnly} onClick={() => setLongTailOnly(!longTailOnly)}>
            Только long tail
          </AnalysisFilterChip>
          <AnalysisFilterChip active={relevantOnly} onClick={() => setRelevantOnly(!relevantOnly)}>
            Только релевантные
          </AnalysisFilterChip>
          <AnalysisFilterChip active={adjacentOnly} onClick={() => setAdjacentOnly(!adjacentOnly)}>
            Смежные
          </AnalysisFilterChip>
        </div>
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <Select value={intent} onValueChange={(value) => setIntent(value as IntentFilter)}>
            <SelectTrigger className="h-8 w-full sm:w-44" aria-label="Фильтр ключей по интенту">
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
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-subtle" />
            <Input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Поиск по ключам"
              aria-label="Поиск по ключам"
              className="h-8 w-full pl-8 text-xs sm:w-56"
            />
          </div>
        </div>
      </div>

      <div className="flex items-center justify-between gap-2 text-[11px] text-muted-foreground">
        <span>
          Ключей: {filtered.length} из {keywords.length}
        </span>
        <span>Сортировка по приоритету или объёму</span>
      </div>

      <DataTable
        columns={columns}
        data={filtered}
        getRowId={(item) => item.keyword}
        expandedRowId={expanded}
        renderExpandedRow={(item) => (
          <div className="space-y-2">
            <p className="text-[10px] text-subtle">
              Покрытие по доменам
            </p>
            <div className="flex flex-wrap gap-1.5">
              {Object.entries(item.coverage).map(([domain, position]) => (
                <span
                  key={domain}
                  className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surface-2 px-2 py-0.5 text-[11px] text-muted-foreground"
                >
                  {domain}
                  <span className={`tabular-nums ${positionTone(position)}`}>
                    {position ?? "—"}
                  </span>
                </span>
              ))}
              {Object.keys(item.coverage).length === 0 ? (
                <span className="text-[11px] text-subtle">
                  Конкуренты не покрывают ключ
                </span>
              ) : null}
              <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surface-2 px-2 py-0.5 text-[11px] text-blue">
                наш сайт
                <span className="tabular-nums">{item.own_position ?? "—"}</span>
              </span>
            </div>
            <p className="text-[11px] leading-relaxed text-muted-foreground">{item.reason}</p>
            {item.intents && item.intents.length > 0 ? (
              <div>
                <p className="text-[10px] text-subtle">Интенты SemRush</p>
                <div className="mt-1">
                  <IntentBadges intents={item.intents} />
                </div>
              </div>
            ) : null}
            {item.serp_features && item.serp_features.length > 0 ? (
              <div>
                <p className="text-[10px] text-subtle">SERP-фичи</p>
                <div className="mt-1">
                  <SerpFeatureBadges features={item.serp_features} max={8} />
                </div>
              </div>
            ) : null}
            {item.trends && item.trends.length > 0 ? (
              <div>
                <p className="text-[10px] text-subtle">Динамика спроса, 12 месяцев</p>
                <div className="mt-1">
                  <TrendBars trends={item.trends} />
                </div>
              </div>
            ) : null}
          </div>
        )}
        initialSorting={[{ id: "priority_score", desc: true }]}
        emptyMessage="Нет ключей под выбранные фильтры."
      />
    </div>
  );
}
