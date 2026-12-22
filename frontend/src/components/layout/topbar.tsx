import { Bell } from "lucide-react";
import { Link, useLocation } from "react-router";

import { GlobalSearch } from "@/components/layout/global-search";
import { ProjectSwitcher } from "@/components/layout/project-switcher";
import { IconButton } from "@/components/ui/icon-button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useRuns } from "@/api/hooks/use-research";
import type { Project } from "@/api/types";
import { ROUTES, routeTo } from "@/lib/routes";
import { useAuth } from "@/providers/auth-context";

const PAGE_TITLES: Record<string, string> = {
  "/": "Workspace",
  "/competitors": "Конкуренты",
  "/research": "Ресерч",
  "/monitoring": "Мониторинг",
  "/modules": "Модули",
  "/settings": "Настройки",
};

interface TopbarProps {
  projects: Project[];
  projectId: number | null;
  isLoading: boolean;
  onProjectChange: (id: number) => void;
}

function UserChip() {
  const { email } = useAuth();
  const initial = email ? email.charAt(0).toUpperCase() : "A";
  return (
    <div className="flex items-center gap-2">
      <span
        className="flex size-7 shrink-0 items-center justify-center rounded-full bg-surface-3 text-[10px] font-medium text-foreground"
        aria-hidden
      >
        {initial}
      </span>
      <span className="hidden min-w-0 flex-col leading-tight md:flex">
        <span className="max-w-[150px] truncate text-[11px] font-medium text-foreground">
          Администратор
        </span>
        <span className="max-w-[150px] truncate text-[9px] text-subtle">
          {email ?? "Полный доступ"}
        </span>
      </span>
    </div>
  );
}

function NotificationsBell({ projectId }: { projectId: number | null }) {
  const runsQuery = useRuns(projectId);
  const activeRuns = (runsQuery.data ?? []).filter(
    (run) => run.status === "pending" || run.status === "running",
  );
  const hasActive = activeRuns.length > 0;

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <IconButton
          label={hasActive ? `Уведомления: активных прогонов ${activeRuns.length}` : "Уведомления"}
          className="relative size-8 rounded-full border border-strong bg-surface-2 text-muted-foreground"
        >
          <Bell className="size-4" strokeWidth={1.75} />
          {hasActive ? (
            <span
              className="absolute right-1.5 top-1.5 size-1.5 rounded-full bg-orange"
              aria-hidden
            />
          ) : null}
        </IconButton>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-64">
        <DropdownMenuLabel>Активные прогоны</DropdownMenuLabel>
        {hasActive ? (
          activeRuns.map((run) => (
            <DropdownMenuItem key={run.id} asChild>
              <Link to={routeTo(ROUTES.research, { project: projectId, run: run.id })}>
                <span className="truncate">
                  {run.query_text ?? `Прогон #${run.id}`}
                </span>
              </Link>
            </DropdownMenuItem>
          ))
        ) : (
          <p className="px-2.5 py-2 text-[11px] text-subtle">Нет активных прогонов</p>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

export function Topbar({
  projects,
  projectId,
  isLoading,
  onProjectChange,
}: TopbarProps) {
  const location = useLocation();
  const title =
    PAGE_TITLES[location.pathname] ??
    Object.entries(PAGE_TITLES).find(
      ([path]) => path !== "/" && location.pathname.startsWith(path),
    )?.[1] ??
    "Research Panel";

  return (
    <header className="sticky top-0 z-20 border-b border-border bg-background">
      <div className="flex h-14 items-center gap-2 px-4 sm:gap-3 sm:px-6 nav:px-8">
        <h1 className="min-w-0 flex-1 truncate text-[22px] font-medium tracking-[-0.02em] text-foreground sm:text-[24px] sm:font-semibold">
          {title}
        </h1>

        <div className="flex shrink-0 items-center gap-2 sm:gap-3">
          <ProjectSwitcher
            projects={projects}
            projectId={projectId}
            isLoading={isLoading}
            onChange={onProjectChange}
          />
          <GlobalSearch
            projects={projects}
            projectId={projectId}
            onProjectChange={onProjectChange}
          />
          <UserChip />
          <NotificationsBell projectId={projectId} />
        </div>
      </div>
    </header>
  );
}
