import { useEffect } from "react";
import { Outlet, useNavigate } from "react-router";
import { toast } from "sonner";

import { Sidebar } from "@/components/layout/sidebar";
import { Topbar } from "@/components/layout/topbar";
import { useProjectContext } from "@/hooks/use-project-context";
import { RUN_IN_PROGRESS_EVENT, type RunInProgressDetail } from "@/lib/api-events";
import { ROUTES, routeTo } from "@/lib/routes";

export function AppShell() {
  const { projects, projectId, isLoading, setProjectId } = useProjectContext();
  const navigate = useNavigate();

  useEffect(() => {
    const handleRunInProgress = (event: Event) => {
      const detail = (event as CustomEvent<RunInProgressDetail>).detail;
      toast.info("Прогон уже идёт", {
        description: detail?.runId ? "Открываем активный прогон." : undefined,
      });
      if (detail?.runId) {
        navigate(routeTo(ROUTES.research, { project: projectId, run: detail.runId }));
      }
    };
    window.addEventListener(RUN_IN_PROGRESS_EVENT, handleRunInProgress);
    return () => window.removeEventListener(RUN_IN_PROGRESS_EVENT, handleRunInProgress);
  }, [navigate, projectId]);

  return (
    <div className="min-h-dvh bg-background text-foreground">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-full focus:bg-white focus:px-4 focus:py-2 focus:text-xs focus:font-medium focus:text-black"
      >
        К содержимому
      </a>

      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[57px] border-r border-border bg-background nav:block">
        <Sidebar projectId={projectId} />
      </aside>

      <div className="flex min-h-dvh flex-col nav:pl-[57px]">
        <Topbar
          projects={projects}
          projectId={projectId}
          isLoading={isLoading}
          onProjectChange={setProjectId}
        />
        <main
          id="main"
          tabIndex={-1}
          className="mx-auto w-full max-w-[1480px] flex-1 px-4 py-5 pb-24  sm:px-6 nav:px-8 nav:py-6 nav:pb-8"
        >
          <Outlet />
        </main>
        <footer className="mx-auto flex w-full max-w-[1480px] items-center justify-between px-4 pb-24 text-[10px] text-subtle sm:px-6 nav:px-8 nav:pb-6">
          <span>Research Panel · локальный контур</span>
          <span className="tabular-nums">v0.1</span>
        </footer>
      </div>

      <div className="fixed inset-x-0 bottom-0 z-40 border-t border-border bg-background nav:hidden">
        <Sidebar projectId={projectId} variant="bottom" />
      </div>
    </div>
  );
}
