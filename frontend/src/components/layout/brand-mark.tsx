import { cn } from "@/lib/utils";

export function BrandMark({ className }: { className?: string }) {
  return (
    <div
      className={cn(
        "flex size-9 items-center justify-center rounded-xl bg-gradient-to-br from-primary via-info to-accent text-[#04121a] shadow-[0_8px_28px_-10px_hsl(var(--primary)/0.7)]",
        className,
      )}
    >
      <svg viewBox="0 0 24 24" fill="none" className="size-5" aria-hidden>
        <circle cx="11" cy="11" r="7" stroke="currentColor" strokeWidth="1.7" opacity="0.55" />
        <circle cx="11" cy="11" r="3.2" stroke="currentColor" strokeWidth="1.7" />
        <path d="M16.2 16.2 20 20" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
        <path d="M3.6 3.6 6.4 6.4" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" opacity="0.55" />
        <circle cx="11" cy="11" r="1" fill="currentColor" />
      </svg>
    </div>
  );
}
