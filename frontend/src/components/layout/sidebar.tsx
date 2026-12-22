import {
  Activity,
  Blocks,
  LayoutDashboard,
  LogOut,
  Search,
  Settings,
  Swords,
  type LucideIcon,
} from "lucide-react";
import { Link, useLocation } from "react-router";

import { ROUTES, routeTo, type AppPath } from "@/lib/routes";
import { useAuth } from "@/providers/auth-context";
import { cn } from "@/lib/utils";

import { BrandMark } from "./brand-mark";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";

interface NavItem {
  to: AppPath;
  label: string;
  icon: LucideIcon;
}

const MAIN_ITEMS: NavItem[] = [
  { to: ROUTES.workspace, label: "Workspace", icon: LayoutDashboard },
  { to: ROUTES.competitors, label: "Конкуренты", icon: Swords },
  { to: ROUTES.research, label: "Ресерч", icon: Search },
  { to: ROUTES.monitoring, label: "Мониторинг", icon: Activity },
  { to: ROUTES.modules, label: "Модули", icon: Blocks },
];

const SETTINGS_ITEM: NavItem = {
  to: ROUTES.settings,
  label: "Настройки",
  icon: Settings,
};

interface SidebarProps {
  projectId: number | null;
  onNavigate?: () => void;
  className?: string;
  variant?: "rail" | "bottom";
}

function isActivePath(pathname: string, to: AppPath): boolean {
  return to === "/" ? pathname === "/" : pathname.startsWith(to);
}

function RailLink({
  item,
  active,
  projectId,
  onNavigate,
  side,
  className,
}: {
  item: NavItem;
  active: boolean;
  projectId: number | null;
  onNavigate?: () => void;
  side: "right" | "top";
  className?: string;
}) {
  const Icon = item.icon;
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Link
          to={routeTo(item.to, { project: projectId })}
          onClick={onNavigate}
          aria-label={item.label}
          aria-current={active ? "page" : undefined}
          className={cn(
            "tap-target flex items-center justify-center rounded-[10px] transition-colors focus-visible:outline focus-visible:outline-1 focus-visible:outline-offset-2 focus-visible:outline-white",
            active
              ? "bg-white text-black"
              : "text-subtle hover:bg-surface-3 hover:text-foreground",
            className,
          )}
        >
          <Icon className="size-[18px]" strokeWidth={1.75} aria-hidden />
          <span className="sr-only">{item.label}</span>
        </Link>
      </TooltipTrigger>
      <TooltipContent side={side} align="center">
        {item.label}
      </TooltipContent>
    </Tooltip>
  );
}

export function Sidebar({ projectId, onNavigate, className, variant = "rail" }: SidebarProps) {
  const location = useLocation();
  const { email, signOut } = useAuth();

  const allItems = [...MAIN_ITEMS, SETTINGS_ITEM];

  if (variant === "bottom") {
    return (
      <TooltipProvider delayDuration={200}>
        <nav
          aria-label="Основная навигация"
          className={cn("flex items-center justify-around gap-1 px-2 py-1.5", className)}
        >
          {allItems.map((item) => (
            <RailLink
              key={item.to}
              item={item}
              active={isActivePath(location.pathname, item.to)}
              projectId={projectId}
              onNavigate={onNavigate}
              side="top"
              className="size-10"
            />
          ))}
          <Tooltip>
            <TooltipTrigger asChild>
              <button
                type="button"
                onClick={signOut}
                aria-label="Выйти"
                className="tap-target flex size-10 items-center justify-center rounded-[10px] text-subtle transition-colors hover:bg-surface-3 hover:text-foreground focus-visible:outline focus-visible:outline-1 focus-visible:outline-offset-2 focus-visible:outline-white"
              >
                <LogOut className="size-[18px]" strokeWidth={1.75} aria-hidden />
                <span className="sr-only">Выйти</span>
              </button>
            </TooltipTrigger>
            <TooltipContent side="top" align="center">
              Выйти{email ? ` · ${email}` : ""}
            </TooltipContent>
          </Tooltip>
        </nav>
      </TooltipProvider>
    );
  }

  return (
    <div className={cn("flex h-full flex-col items-center gap-4 py-4", className)}>
      <TooltipProvider delayDuration={200}>
        <Tooltip>
          <TooltipTrigger asChild>
            <Link
              to={routeTo(ROUTES.workspace, { project: projectId })}
              onClick={onNavigate}
              aria-label="Research Panel — на главную"
              className="rounded-[10px] focus-visible:outline focus-visible:outline-1 focus-visible:outline-offset-2 focus-visible:outline-white"
            >
              <BrandMark />
            </Link>
          </TooltipTrigger>
          <TooltipContent side="right" align="center">
            Research Panel
          </TooltipContent>
        </Tooltip>

        <nav
          aria-label="Основная навигация"
          className="flex flex-1 flex-col items-center gap-1.5"
        >
          {MAIN_ITEMS.map((item) => (
            <RailLink
              key={item.to}
              item={item}
              active={isActivePath(location.pathname, item.to)}
              projectId={projectId}
              onNavigate={onNavigate}
              side="right"
              className="size-9"
            />
          ))}
        </nav>

        <div className="flex flex-col items-center gap-1.5">
          <RailLink
            item={SETTINGS_ITEM}
            active={isActivePath(location.pathname, SETTINGS_ITEM.to)}
            projectId={projectId}
            onNavigate={onNavigate}
            side="right"
            className="size-9"
          />
          <Tooltip>
            <TooltipTrigger asChild>
              <button
                type="button"
                onClick={signOut}
                aria-label="Выйти"
                className="tap-target flex size-9 items-center justify-center rounded-[10px] text-subtle transition-colors hover:bg-surface-3 hover:text-foreground focus-visible:outline focus-visible:outline-1 focus-visible:outline-offset-2 focus-visible:outline-white"
              >
                <LogOut className="size-[18px]" strokeWidth={1.75} aria-hidden />
                <span className="sr-only">Выйти</span>
              </button>
            </TooltipTrigger>
            <TooltipContent side="right" align="center">
              Выйти{email ? ` · ${email}` : ""}
            </TooltipContent>
          </Tooltip>
        </div>
      </TooltipProvider>
    </div>
  );
}
