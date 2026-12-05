import type { ColumnDef } from "@tanstack/react-table";
import {
  ArrowDownToLine,
  ArrowUpFromLine,
  GitCompareArrows,
  KeyRound,
  Type,
} from "lucide-react";
import { useMemo } from "react";

import { DataTable } from "@/components/common/data-table";
import { DeltaIndicator } from "@/components/common/delta-indicator";
import { EmptyState } from "@/components/common/empty-state";
import { Badge } from "@/components/ui/badge";
import type {
  DiffSummary,
  KeywordDiff,
  MonitoringDiff,
  PositionDiff,
  SerpDiffItem,
} from "@/api/types";
import { formatDateTime, formatNumber } from "@/lib/format";

const SUMMARY_ITEMS: { key: keyof DiffSummary; label: string; tone: "success" | "danger" | "secondary" | "info" }[] = [
  { key: "improved", label: "Рост", tone: "success" },
  { key: "declined", label: "Падение", tone: "danger" },
  { key: "entered", label: "Вошли", tone: "info" },
  { key: "left", label: "Вышли", tone: "danger" },
  { key: "meta_changed", label: "Мета", tone: "secondary" },
  { key: "new_keywords", label: "Новые ключи", tone: "success" },
  { key: "lost_keywords", label: "Потерянные", tone: "danger" },
];

const COMPACT_ITEMS: { key: keyof DiffSummary; label: string; short: string; tone: "success" | "danger" | "secondary" | "info" }[] = [
  { key: "improved", label: "Рост", short: "↑", tone: "success" },
  { key: "declined", label: "Падение", short: "↓", tone: "danger" },
  { key: "entered", label: "Вошли", short: "+", tone: "info" },
  { key: "left", label: "Вышли", short: "−", tone: "danger" },
  { key: "meta_changed", label: "Мета", short: "meta", tone: "secondary" },
  { key: "new_keywords", label: "Новые ключи", short: "+keys", tone: "success" },
  { key: "lost_keywords", label: "Потерянные ключи", short: "−keys", tone: "danger" },
];

export function DiffSummaryChips({
  summary,
  compact = false,
}: {
  summary: DiffSummary;
  compact?: boolean;
}) {
  if (compact) {
    return (
      <div className="flex flex-wrap gap-1">
        {COMPACT_ITEMS.map((item) => (
          <Badge
            key={item.key}
            variant={item.tone}
            className="font-normal tabular-nums"
            title={`${item.label}: ${summary[item.key]}`}
          >
            <span className="opacity-70">{item.short}</span>
            {summary[item.key]}
          </Badge>
        ))}
      </div>
    );
  }

  return (
    <div className="flex flex-wrap gap-1.5">
      {SUMMARY_ITEMS.map((item) => (
        <Badge key={item.key} variant={item.tone} className="font-normal">
          {item.label}
          <span className="tabular-nums">{summary[item.key]}</span>
        </Badge>
      ))}
    </div>
  );
}

function DomainCell({ domain, url }: { domain: string; url: string | null }) {
  return (
    <div className="min-w-0">
      <p className="truncate font-medium text-foreground">{domain}</p>
      {url ? (
        <p className="mt-0.5 truncate font-mono text-[10px] text-muted-foreground/60" title={url}>
          {url}
        </p>
      ) : null}
    </div>
  );
}

function KeywordChips({ items, tone }: { items: KeywordDiff[]; tone: "success" | "danger" }) {
  if (items.length === 0) {
    return <p className="text-[11px] text-muted-foreground/60">Нет изменений</p>;
  }
  return (
    <ul className="space-y-1.5">
      {items.map((item) => (
        <li
          key={`${item.keyword}-${item.domain ?? ""}`}
          className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px]"
        >
          <Badge variant={tone} className="font-normal">
            {item.keyword}
          </Badge>
          {item.domain ? <span className="text-muted-foreground">{item.domain}</span> : null}
          {item.volume !== null ? (
            <span className="tabular-nums text-muted-foreground/60">{formatNumber(item.volume)}</span>
          ) : null}
          {item.position !== null ? (
            <span className="tabular-nums text-muted-foreground/60">#{item.position}</span>
          ) : null}
        </li>
      ))}
    </ul>
  );
}

function SerpDiffList({ items }: { items: SerpDiffItem[] }) {
  if (items.length === 0) {
    return <p className="text-[11px] text-muted-foreground/60">Нет изменений</p>;
  }
  return (
    <ul className="space-y-2">
      {items.map((item) => (
        <li key={`${item.domain}-${item.position ?? "x"}`} className="rounded-lg border border-white/[0.05] bg-black/20 px-2.5 py-2">
          <div className="flex items-center justify-between gap-2">
            <span className="truncate text-xs font-medium text-foreground">{item.domain}</span>
            {item.position !== null ? (
              <Badge variant="outline" className="font-normal">
                #{item.position}
              </Badge>
            ) : null}
          </div>
          {item.title ? (
            <p className="mt-1 line-clamp-1 text-[10px] text-muted-foreground" title={item.title}>
              {item.title}
            </p>
          ) : null}
        </li>
      ))}
    </ul>
  );
}

interface MonitoringDiffViewProps {
  diff: MonitoringDiff;
  detail: "minimal" | "extended";
}

export function MonitoringDiffView({ diff, detail }: MonitoringDiffViewProps) {
  const columns = useMemo<ColumnDef<PositionDiff>[]>(
    () => [
      {
        accessorKey: "domain",
        header: "Домен",
        cell: ({ row }) => <DomainCell domain={row.original.domain} url={row.original.url} />,
      },
      {
        accessorKey: "before",
        header: "Было",
        cell: ({ row }) => (
          <span className="tabular-nums text-muted-foreground">
            {row.original.before ?? "—"}
          </span>
        ),
      },
      {
        accessorKey: "after",
        header: "Стало",
        cell: ({ row }) => (
          <span className="tabular-nums text-foreground">{row.original.after ?? "—"}</span>
        ),
      },
      {
        accessorKey: "delta",
        header: "Дельта",
        cell: ({ row }) =>
          row.original.delta === null ? (
            <span className="text-muted-foreground/60">—</span>
          ) : (
            <DeltaIndicator delta={row.original.delta} lowerIsBetter />
          ),
      },
      {
        id: "flags",
        header: "",
        enableSorting: false,
        cell: ({ row }) => (
          <div className="flex justify-end gap-1">
            {row.original.is_own ? <Badge variant="default">Наш</Badge> : null}
            {row.original.is_competitor ? <Badge variant="violet">Конкурент</Badge> : null}
          </div>
        ),
      },
    ],
    [],
  );

  if (diff.baseline) {
    return (
      <EmptyState
        icon={GitCompareArrows}
        title="Первый снимок — сравнивать не с чем"
        description="Динамика появится после следующего прогона мониторинга."
      />
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant="info" className="gap-1.5 font-normal">
          <GitCompareArrows className="size-3" />
          Снимок #{diff.run_id}
        </Badge>
        <span className="text-[11px] text-muted-foreground">
          {diff.previous_run_id ? `Сравнение с #${diff.previous_run_id} · ` : ""}
          {formatDateTime(diff.created_at)}
        </span>
        {diff.query ? (
          <Badge variant="outline" className="font-normal">
            {diff.query}
          </Badge>
        ) : null}
        {!diff.has_changes ? (
          <Badge variant="success" className="ml-auto">
            Нет динамики
          </Badge>
        ) : null}
      </div>

      <DiffSummaryChips summary={diff.summary} />

      {!diff.has_changes ? (
        <EmptyState
          icon={GitCompareArrows}
          title="Нет динамики"
          description="Позиции, выдача, мета-теги и ключи не изменились относительно предыдущего снимка."
          compact
        />
      ) : null}

      <section className="rounded-xl border border-white/[0.07] bg-white/[0.015]">
        <div className="border-b border-white/[0.06] px-4 py-3">
          <p className="text-sm font-medium text-foreground">Позиции</p>
          <p className="mt-0.5 text-[11px] text-muted-foreground">
            Положительная дельта — улучшение позиции.
          </p>
        </div>
        <div className="p-2">
          <DataTable
            columns={columns}
            data={diff.positions}
            initialSorting={[{ id: "delta", desc: true }]}
            emptyMessage="Позиции не изменились."
          />
        </div>
      </section>

      {detail === "minimal" ? (
        <p className="text-[11px] text-muted-foreground/60">
          Подробности о составе выдачи, мета-тегах и ключах — в режиме «Расширенно».
        </p>
      ) : (
        <div className="space-y-4">
          <div className="grid gap-4 lg:grid-cols-2">
            <section className="rounded-xl border border-white/[0.07] bg-white/[0.015] p-4">
              <div className="flex items-center gap-2">
                <ArrowUpFromLine className="size-4 text-success" />
                <p className="text-sm font-medium text-foreground">Вошли в выдачу</p>
              </div>
              <div className="mt-3">
                <SerpDiffList items={diff.serp_entered} />
              </div>
            </section>
            <section className="rounded-xl border border-white/[0.07] bg-white/[0.015] p-4">
              <div className="flex items-center gap-2">
                <ArrowDownToLine className="size-4 text-destructive" />
                <p className="text-sm font-medium text-foreground">Вышли из выдачи</p>
              </div>
              <div className="mt-3">
                <SerpDiffList items={diff.serp_left} />
              </div>
            </section>
          </div>

          <section className="rounded-xl border border-white/[0.07] bg-white/[0.015] p-4">
            <div className="flex items-center gap-2">
              <Type className="size-4 text-accent" />
              <p className="text-sm font-medium text-foreground">Изменения мета-тегов</p>
            </div>
            {diff.meta_changes.length === 0 ? (
              <p className="mt-3 text-[11px] text-muted-foreground/60">
                Тайтлы и дескрипшены не изменились.
              </p>
            ) : (
              <ul className="mt-3 space-y-3">
                {diff.meta_changes.map((change, index) => (
                  <li
                    key={`${change.domain}-${change.field}-${index}`}
                    className="rounded-lg border border-white/[0.06] bg-black/20 p-3"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-medium text-foreground">{change.domain}</span>
                      <Badge variant="outline" className="font-normal">
                        {change.field === "title"
                          ? "Title"
                          : change.field === "description"
                            ? "Description"
                            : "H1"}
                      </Badge>
                    </div>
                    <div className="mt-2 grid gap-2 text-[11px] leading-relaxed sm:grid-cols-2">
                      <p className="rounded-md border border-destructive/15 bg-destructive/[0.04] px-2.5 py-2 text-muted-foreground">
                        <span className="mb-0.5 block text-[10px] uppercase tracking-[0.12em] text-destructive/80">
                          Было
                        </span>
                        {change.before || "—"}
                      </p>
                      <p className="rounded-md border border-success/15 bg-success/[0.04] px-2.5 py-2 text-muted-foreground">
                        <span className="mb-0.5 block text-[10px] uppercase tracking-[0.12em] text-success/80">
                          Стало
                        </span>
                        {change.after || "—"}
                      </p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <div className="grid gap-4 lg:grid-cols-2">
            <section className="rounded-xl border border-white/[0.07] bg-white/[0.015] p-4">
              <div className="flex items-center gap-2">
                <KeyRound className="size-4 text-success" />
                <p className="text-sm font-medium text-foreground">Новые ключи</p>
              </div>
              <div className="mt-3">
                <KeywordChips items={diff.new_keywords} tone="success" />
              </div>
            </section>
            <section className="rounded-xl border border-white/[0.07] bg-white/[0.015] p-4">
              <div className="flex items-center gap-2">
                <KeyRound className="size-4 text-destructive" />
                <p className="text-sm font-medium text-foreground">Потерянные ключи</p>
              </div>
              <div className="mt-3">
                <KeywordChips items={diff.lost_keywords} tone="danger" />
              </div>
            </section>
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
        <ArrowDownToLine className="size-3.5" />
        Снимки хранятся согласно retention_days в настройках.
      </div>
    </div>
  );
}
