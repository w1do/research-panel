import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

import { SOURCE_LABELS } from "./analysis-sources";

export function KdBadge({ value }: { value: number | null | undefined }) {
  if (value === null || value === undefined) {
    return <span className="text-muted-foreground/40">—</span>;
  }
  const variant = value <= 30 ? "success" : value <= 69 ? "warning" : "danger";
  return (
    <Badge variant={variant} className={cn("min-w-8 justify-center px-1.5 py-0 font-normal tabular-nums")}>
      {value}
    </Badge>
  );
}

export function SourceBadges({ sources }: { sources?: string[] }) {
  if (!sources || sources.length === 0) {
    return <span className="text-muted-foreground/40">—</span>;
  }
  return (
    <div className="flex max-w-[260px] flex-wrap gap-1">
      {sources.map((source) => (
        <Badge
          key={source}
          variant="outline"
          className="whitespace-nowrap px-1.5 py-0 text-[9px] font-normal text-muted-foreground"
          title={source}
        >
          {SOURCE_LABELS[source] ?? source}
        </Badge>
      ))}
    </div>
  );
}
