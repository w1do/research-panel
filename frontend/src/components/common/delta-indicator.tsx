import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";

import { deltaTone, formatDelta } from "@/lib/format";
import { cn } from "@/lib/utils";

interface DeltaIndicatorProps {
  delta: number;
  lowerIsBetter?: boolean;
  className?: string;
  suffix?: string;
}

const TONE_CLASSES = {
  positive: "bg-green text-white",
  negative: "bg-orange text-white",
  neutral: "bg-surface-3 text-muted-foreground",
} as const;

export function DeltaIndicator({
  delta,
  lowerIsBetter = false,
  className,
  suffix,
}: DeltaIndicatorProps) {
  const tone = deltaTone(delta, lowerIsBetter);
  const Icon = delta === 0 ? Minus : delta > 0 ? ArrowUpRight : ArrowDownRight;
  const direction = delta === 0 ? "без изменений" : delta > 0 ? "рост" : "снижение";

  return (
    <span
      className={cn(
        "inline-flex items-center gap-0.5 rounded-full px-1.5 py-0.5 text-[10px] font-medium leading-none tabular-nums",
        TONE_CLASSES[tone],
        className,
      )}
      title={`${direction}: ${formatDelta(delta)}`}
    >
      <Icon className="size-3" aria-hidden />
      <span aria-label={`${direction} ${formatDelta(delta)}`}>{formatDelta(delta)}</span>
      {suffix ? <span className="text-muted-foreground">{suffix}</span> : null}
    </span>
  );
}
