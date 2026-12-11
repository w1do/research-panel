import {
  CheckCircle2,
  CircleAlert,
  CircleSlash2,
  MinusCircle,
  SkipForward,
  XCircle,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import type { SourceStatuses } from "@/api/types";
import { SOURCE_LABELS, SOURCE_ORDER } from "@/lib/constants";
import { formatDuration, pluralRu } from "@/lib/format";
import { cn } from "@/lib/utils";

const STATUS_ICON = {
  success: CheckCircle2,
  partial: CircleAlert,
  empty: MinusCircle,
  error: XCircle,
  disabled: CircleSlash2,
  skipped: SkipForward,
} as const;

const STATUS_TONE = {
  success: "text-success",
  partial: "text-warning",
  empty: "text-muted-foreground",
  error: "text-destructive",
  disabled: "text-muted-foreground/60",
  skipped: "text-muted-foreground/60",
} as const;

const STATUS_LABEL = {
  success: "Успешно",
  partial: "Частично",
  empty: "Пусто",
  error: "Ошибка",
  disabled: "Отключён",
  skipped: "Пропущен",
} as const;

export function SourceStatuses({ statuses }: { statuses: SourceStatuses }) {
  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      {SOURCE_ORDER.map((source) => {
        const info = statuses[source];
        if (!info) return null;
        const Icon = STATUS_ICON[info.status];
        return (
          <div
            key={source}
            className="rounded-xl border border-white/[0.07] bg-white/[0.02] px-4 py-3"
          >
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-medium text-foreground">{SOURCE_LABELS[source]}</p>
              <Badge variant="outline" className="gap-1 font-normal">
                <Icon className={cn("size-3", STATUS_TONE[info.status])} />
                {STATUS_LABEL[info.status]}
              </Badge>
            </div>
            <div className="mt-2 flex items-center justify-between gap-2 text-[11px] text-muted-foreground">
              <span>
                {info.items > 0
                  ? `${info.items} ${pluralRu(info.items, ["элемент", "элемента", "элементов"])}`
                  : "Нет данных"}
              </span>
              {info.duration_ms !== null ? (
                <span className="tabular-nums text-muted-foreground/60">
                  {formatDuration(info.duration_ms)}
                </span>
              ) : null}
            </div>
            {info.message ? (
              <p className="mt-1 line-clamp-2 text-[11px] leading-relaxed text-muted-foreground/80" title={info.message}>
                {info.message}
              </p>
            ) : null}
            {info.error ? (
              <p
                className="mt-1 line-clamp-2 text-[11px] leading-relaxed text-destructive/90"
                title={info.error}
              >
                {info.error}
              </p>
            ) : null}
          </div>
        );
      })}
    </div>
  );
}
