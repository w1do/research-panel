import type { ColumnDef } from "@tanstack/react-table";
import { ArrowUpRight, SearchX } from "lucide-react";
import { useMemo } from "react";

import { DataTable } from "@/components/common/data-table";
import { EmptyState } from "@/components/common/empty-state";
import { Badge } from "@/components/ui/badge";
import type { SerpItem } from "@/api/types";
import { cn } from "@/lib/utils";

export function SerpTab({ items, competitors }: { items: SerpItem[]; competitors: string[] }) {
  const columns = useMemo<ColumnDef<SerpItem>[]>(
    () => [
      {
        accessorKey: "position",
        header: "Поз.",
        cell: ({ row }) => (
          <span
            className={cn(
              "inline-flex size-7 items-center justify-center rounded-md border text-xs font-semibold tabular-nums",
              row.original.position <= 3
                ? "border-primary/30 bg-primary/10 text-primary"
                : "border-white/[0.08] bg-white/[0.03] text-muted-foreground",
            )}
          >
            {row.original.position}
          </span>
        ),
      },
      {
        accessorKey: "domain",
        header: "Домен",
        cell: ({ row }) => {
          const item = row.original;
          return (
            <div className="flex min-w-0 items-center gap-2">
              <a
                href={item.url}
                target="_blank"
                rel="noreferrer noopener"
                className="inline-flex max-w-[190px] items-center gap-1 truncate font-medium text-foreground transition-colors hover:text-primary"
                title={item.domain}
              >
                <span className="truncate">{item.domain}</span>
                <ArrowUpRight className="size-3 shrink-0 text-muted-foreground/50" />
              </a>
              {item.is_own ? <Badge variant="default">Наш</Badge> : null}
              {!item.is_own && item.is_competitor ? (
                <Badge variant="violet">Конкурент</Badge>
              ) : null}
              {!item.is_own && !item.is_competitor && competitors.includes(item.domain) ? (
                <Badge variant="violet">Конкурент</Badge>
              ) : null}
            </div>
          );
        },
      },
      {
        accessorKey: "url",
        header: "URL",
        enableSorting: false,
        cell: ({ row }) => (
          <span
            className="block max-w-[260px] truncate font-mono text-[11px] text-muted-foreground"
            title={row.original.url}
          >
            {row.original.url}
          </span>
        ),
      },
      {
        accessorKey: "title",
        header: "Title",
        enableSorting: false,
        cell: ({ row }) => (
          <span
            className="line-clamp-2 min-w-[180px] max-w-[300px] text-[13px] leading-snug text-foreground/90"
            title={row.original.title}
          >
            {row.original.title || "—"}
          </span>
        ),
      },
      {
        accessorKey: "description",
        header: "Description",
        enableSorting: false,
        cell: ({ row }) => (
          <span
            className="line-clamp-2 min-w-[220px] max-w-[360px] text-xs leading-relaxed text-muted-foreground"
            title={row.original.description}
          >
            {row.original.description || "—"}
          </span>
        ),
      },
    ],
    [competitors],
  );

  if (items.length === 0) {
    return (
      <EmptyState
        icon={SearchX}
        title="Выдача не собрана"
        description="SerpAPI не вернул органические результаты. Проверьте настройки сервиса и повторите прогон."
      />
    );
  }

  return (
    <DataTable
      columns={columns}
      data={items}
      initialSorting={[{ id: "position", desc: false }]}
      getRowClassName={(item) =>
        item.is_own
          ? "bg-primary/[0.045] border-l-2 border-l-primary/50"
          : item.is_competitor
            ? "bg-accent/[0.025]"
            : ""
      }
    />
  );
}
