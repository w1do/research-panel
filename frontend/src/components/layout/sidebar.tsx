import { Activity, LayoutDashboard, LogOut, Search, Settings, Swords } from "lucide-react";
import { Link, useLocation } from "react-router";

import { ROUTES, routeTo, type AppPath } from "@/lib/routes";
import { useAuth } from "@/providers/auth-context";
import { cn } from "@/lib/utils";

import { BrandMark } from "./brand-mark";

const NAV_ITEMS = [
  { to: ROUTES.workspace, label: "Workspace", icon: LayoutDashboard },
  { to: ROUTES.competitors, label: "Конкуренты", icon: Swords },
  { to: ROUTES.research, label: "Поиск", icon: Search },
  { to: ROUTES.monitoring, label: "Мониторинг", icon: Activity },
  { to: ROUTES.settings, label: "Настройки", icon: Settings },
] satisfies { to: AppPath; label: string; icon: typeof LayoutDashboard }[];

interface SidebarProps {
  projectId: number | null;
  onNavigate?: () => void;
  className?: string;
}

export function Sidebar({ projectId, onNavigate, className }: SidebarProps) {
  const location = useLocation();
  const { email, signOut } = useAuth();

  return (
    <div className={cn("flex h-full flex-col", className)}>
      <div className="flex items-center gap-3 px-5 py-5">
        <BrandMark />
        <div className="min-w-0">
          <p className="font-display text-[13px] font-semibold tracking-[0.14em] text-foreground">
            RESEARCH PANEL
          </p>
          <p className="text-[11px] text-muted-foreground">SEO workspace</p>
        </div>
      </div>

      <div className="px-4 pb-2 pt-4">
        <p className="eyebrow px-2">Навигация</p>
      </div>
      <nav className="flex flex-1 flex-col gap-1 px-3">
        {NAV_ITEMS.map((item) => {
          const active =
            item.to === "/" ? location.pathname === "/" : location.pathname.startsWith(item.to);
          const Icon = item.icon;
          return (
            <Link
              key={item.to}
              to={routeTo(item.to, { project: projectId })}
              onClick={onNavigate}
              aria-current={active ? "page" : undefined}
              className={cn(
                "group relative flex items-center gap-3 rounded-xl px-3 py-2.5 transition-colors",
                active
                  ? "bg-white/[0.06] text-foreground"
                  : "text-muted-foreground hover:bg-white/[0.035] hover:text-foreground",
              )}
            >
              {active ? (
                <span className="absolute inset-y-2 left-0 w-0.5 rounded-full bg-gradient-to-b from-primary to-accent" />
              ) : null}
              <Icon
                className={cn(
                  "size-4 shrink-0 transition-colors",
                  active ? "text-primary" : "text-muted-foreground/80 group-hover:text-foreground",
                )}
              />
              <span className="flex-1 truncate text-sm font-medium">{item.label}</span>
              {active ? <span className="size-1.5 rounded-full bg-primary/80" /> : null}
            </Link>
          );
        })}
      </nav>

      <div className="m-3 space-y-3 rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
        <div className="flex items-center gap-2.5">
          <div className="flex size-8 shrink-0 items-center justify-center rounded-full border border-white/10 bg-gradient-to-br from-white/[0.09] to-white/[0.02] text-xs font-semibold uppercase text-foreground">
            {email ? email.charAt(0) : "A"}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs font-medium text-foreground">{email ?? "Администратор"}</p>
            <p className="text-[11px] text-muted-foreground">Полный доступ</p>
          </div>
          <button
            type="button"
            onClick={signOut}
            title="Выйти"
            aria-label="Выйти"
            className="rounded-md p-1.5 text-muted-foreground transition-colors hover:bg-white/[0.06] hover:text-foreground"
          >
            <LogOut className="size-4" />
          </button>
        </div>
      </div>
    </div>
  );
}
