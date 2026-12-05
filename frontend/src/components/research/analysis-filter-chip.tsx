import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

export function AnalysisFilterChip({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={cn(
        "rounded-full border px-2.5 py-1 text-[11px] font-medium transition-colors",
        active
          ? "border-primary/30 bg-primary/10 text-primary"
          : "border-white/[0.07] bg-white/[0.02] text-muted-foreground hover:text-foreground",
      )}
    >
      {children}
    </button>
  );
}
