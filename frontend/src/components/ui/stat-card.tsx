import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

interface StatCardProps {
  label: string;
  value: ReactNode;
  hint?: string;
  icon?: LucideIcon;
  className?: string;
}

export function StatCard({ label, value, hint, icon: Icon, className }: StatCardProps) {
  return (
    <div className={cn("panel flex items-center gap-3 px-4 py-3.5", className)}>
      {Icon ? (
        <div className="flex size-9 shrink-0 items-center justify-center rounded-xl border border-border bg-surface-2">
          <Icon className="size-4 text-subtle" strokeWidth={1.75} aria-hidden />
        </div>
      ) : null}
      <div className="min-w-0">
        <p className="text-[10px] leading-none text-subtle">{label}</p>
        <p className="mt-1.5 flex items-baseline gap-2">
          <span className="text-[24px] font-medium leading-none tracking-[-0.02em] tabular-nums text-foreground sm:text-[30px]">
            {value}
          </span>
          {hint ? <span className="hidden truncate text-[10px] text-subtle sm:inline">{hint}</span> : null}
        </p>
      </div>
    </div>
  );
}
