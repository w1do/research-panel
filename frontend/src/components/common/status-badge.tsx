import { Badge } from "@/components/ui/badge";
import type { RecommendationStatus, RunStatus, SourceRunStatus } from "@/api/types";
import { RUN_STATUS_LABELS } from "@/lib/constants";
import { cn } from "@/lib/utils";

const RUN_VARIANTS: Record<RunStatus, "secondary" | "info" | "success" | "warning" | "danger"> = {
  pending: "secondary",
  running: "info",
  success: "success",
  partial: "warning",
  error: "danger",
};

const SOURCE_VARIANTS: Record<SourceRunStatus, "secondary" | "success" | "warning" | "danger"> = {
  success: "success",
  partial: "warning",
  empty: "secondary",
  error: "danger",
  disabled: "secondary",
  skipped: "secondary",
};

const SOURCE_LABELS: Record<SourceRunStatus, string> = {
  success: "Успешно",
  partial: "Частично",
  empty: "Пусто",
  error: "Ошибка",
  disabled: "Отключён",
  skipped: "Пропущен",
};

export function RunStatusBadge({ status, className }: { status: RunStatus; className?: string }) {
  return (
    <Badge variant={RUN_VARIANTS[status]} className={className}>
      {status === "running" ? (
        <span className="relative flex size-1.5">
          <span className="absolute inline-flex size-full animate-ping rounded-full bg-current opacity-60" />
          <span className="relative inline-flex size-1.5 rounded-full bg-current" />
        </span>
      ) : (
        <span className="size-1.5 rounded-full bg-current" />
      )}
      {RUN_STATUS_LABELS[status]}
    </Badge>
  );
}

export function SourceStatusBadge({
  status,
  className,
}: {
  status: SourceRunStatus;
  className?: string;
}) {
  return (
    <Badge variant={SOURCE_VARIANTS[status]} className={cn("capitalize", className)}>
      {SOURCE_LABELS[status]}
    </Badge>
  );
}

export function RecommendationStatusBadge({ status }: { status: RecommendationStatus }) {
  return (
    <Badge variant={status === "success" ? "success" : "danger"}>
      {status === "success" ? "Готово" : "Ошибка генерации"}
    </Badge>
  );
}
