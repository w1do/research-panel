import { Radar } from "lucide-react";
import { cn } from "@/lib/utils";

export function BrandMark({ className }: { className?: string }) {
  return (
    <div
      className={cn(
        "flex size-8 items-center justify-center rounded-[10px] bg-white text-black",
        className,
      )}
      aria-hidden
    >
      <Radar className="size-[18px]" strokeWidth={1.75} />
    </div>
  );
}
