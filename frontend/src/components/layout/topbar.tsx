import { Menu } from "lucide-react";
import { useLocation } from "react-router";

import { ProjectSwitcher } from "@/components/layout/project-switcher";
import { Button } from "@/components/ui/button";
import type { Project } from "@/api/types";

const PAGE_TITLES: Record<string, string> = {
  "/": "Workspace",
  "/competitors": "Конкуренты",
  "/research": "Поиск",
  "/monitoring": "Мониторинг",
  "/settings": "Настройки",
};

interface TopbarProps {
  projects: Project[];
  projectId: number | null;
  isLoading: boolean;
  onProjectChange: (id: number) => void;
  onOpenMenu: () => void;
}

export function Topbar({
  projects,
  projectId,
  isLoading,
  onProjectChange,
  onOpenMenu,
}: TopbarProps) {
  const location = useLocation();
  const title =
    PAGE_TITLES[location.pathname] ??
    Object.entries(PAGE_TITLES).find(([path]) => path !== "/" && location.pathname.startsWith(path))?.[1] ??
    "Research Panel";

  return (
    <header className="sticky top-0 z-20 border-b border-white/[0.06] bg-[#05080f]/65 backdrop-blur-2xl">
      <div className="flex h-16 items-center gap-3 px-4 sm:px-6 lg:px-10">
        <Button
          variant="ghost"
          size="icon"
          className="lg:hidden"
          onClick={onOpenMenu}
          aria-label="Открыть меню"
        >
          <Menu className="size-5" />
        </Button>

        <div className="min-w-0 flex-1">
          <p className="eyebrow hidden sm:block">Research Panel</p>
          <h1 className="truncate font-display text-sm font-semibold tracking-tight text-foreground sm:text-base">
            {title}
          </h1>
        </div>

        <ProjectSwitcher
          projects={projects}
          projectId={projectId}
          isLoading={isLoading}
          onChange={onProjectChange}
        />
      </div>
    </header>
  );
}
