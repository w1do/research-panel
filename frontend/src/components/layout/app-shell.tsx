import { useEffect, useState } from "react";
import { Outlet, useNavigate } from "react-router";
import { toast } from "sonner";

import { Sidebar } from "@/components/layout/sidebar";
import { Topbar } from "@/components/layout/topbar";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { useProjectContext } from "@/hooks/use-project-context";
import { RUN_IN_PROGRESS_EVENT, type RunInProgressDetail } from "@/lib/api-events";
import { ROUTES, routeTo } from "@/lib/routes";

export function AppShell() {
  const { projects, projectId, isLoading, setProjectId } = useProjectContext();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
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
    <div className="relative min-h-dvh">
      <div className="pointer-events-none fixed inset-0 z-0 grid-lines opacity-50" aria-hidden />
      <div className="pointer-events-none fixed inset-0 z-0 noise opacity-60" aria-hidden />

      <aside className="fixed inset-y-0 left-0 z-30 hidden w-[252px] border-r border-white/[0.06] bg-[#05080f]/70 backdrop-blur-2xl lg:block">
        <Sidebar projectId={projectId} />
      </aside>

      <Dialog open={mobileMenuOpen} onOpenChange={setMobileMenuOpen}>
        <DialogContent className="inset-y-0 left-0 right-auto bottom-0 m-0 h-dvh max-h-dvh w-[280px] max-w-[85vw] rounded-none border-y-0 border-l-0 bg-[#05080f] p-0">
          <DialogTitle className="sr-only">Меню</DialogTitle>
          <Sidebar projectId={projectId} onNavigate={() => setMobileMenuOpen(false)} />
        </DialogContent>
      </Dialog>

      <div className="relative z-10 flex min-h-dvh flex-col lg:pl-[252px]">
        <Topbar
          projects={projects}
          projectId={projectId}
          isLoading={isLoading}
          onProjectChange={setProjectId}
          onOpenMenu={() => setMobileMenuOpen(true)}
        />
        <main className="mx-auto w-full max-w-[1480px] flex-1 px-4 py-6 sm:px-6 lg:px-10 lg:py-8">
          <Outlet />
        </main>
        <footer className="mx-auto flex w-full max-w-[1480px] items-center justify-between px-4 pb-6 text-[11px] text-muted-foreground/70 sm:px-6 lg:px-10">
          <span>Research Panel · локальный контур</span>
          <span className="tabular-nums">v0.1</span>
        </footer>
      </div>
    </div>
  );
}
