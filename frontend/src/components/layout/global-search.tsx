import { FolderKanban, Search } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router";

import type { Project } from "@/api/types";
import { ROUTES, routeTo, type AppPath } from "@/lib/routes";

const PAGES: { to: AppPath; label: string }[] = [
  { to: ROUTES.workspace, label: "Workspace" },
  { to: ROUTES.competitors, label: "Конкуренты" },
  { to: ROUTES.research, label: "Ресерч" },
  { to: ROUTES.monitoring, label: "Мониторинг" },
  { to: ROUTES.modules, label: "Модули" },
  { to: ROUTES.settings, label: "Настройки" },
];

interface GlobalSearchProps {
  projects: Project[];
  projectId: number | null;
  onProjectChange: (id: number) => void;
}

export function GlobalSearch({ projects, projectId, onProjectChange }: GlobalSearchProps) {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();
  const term = query.trim().toLowerCase();

  const pageHits = useMemo(
    () => PAGES.filter((page) => page.label.toLowerCase().includes(term)),
    [term],
  );
  const projectHits = useMemo(
    () =>
      projects
        .filter((project) => project.name.toLowerCase().includes(term))
        .slice(0, 5),
    [projects, term],
  );

  useEffect(() => {
    if (!open) return;
    const handlePointerDown = (event: PointerEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", handlePointerDown);
    return () => document.removeEventListener("pointerdown", handlePointerDown);
  }, [open]);

  const go = (to: AppPath, project?: number) => {
    if (project !== undefined) onProjectChange(project);
    navigate(routeTo(to, { project: project ?? projectId }));
    setOpen(false);
    setQuery("");
  };

  const handleSubmit = () => {
    if (pageHits[0]) {
      go(pageHits[0].to);
      return;
    }
    if (projectHits[0]) go(ROUTES.workspace, projectHits[0].id);
  };

  const hasResults = pageHits.length > 0 || projectHits.length > 0;

  return (
    <div ref={rootRef} role="search" className="relative hidden lg:block">
      <Search
        className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-subtle"
        aria-hidden
      />
      <input
        type="search"
        value={query}
        onChange={(event) => {
          setQuery(event.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={(event) => {
          if (event.key === "Escape") setOpen(false);
          if (event.key === "Enter") {
            event.preventDefault();
            handleSubmit();
          }
        }}
        placeholder="Поиск по панели"
        aria-label="Поиск по разделам и проектам"
        aria-expanded={open}
        aria-controls="global-search-results"
        className="h-[30px] w-40 rounded-full border border-[#252527] bg-surface-2 pl-8 pr-3 text-[11px] text-foreground placeholder:text-[#666666] focus-visible:outline focus-visible:outline-1 focus-visible:outline-offset-2 focus-visible:outline-white lg:w-56"
      />
      {open ? (
        <div
          id="global-search-results"
          role="listbox"
          aria-label="Результаты поиска"
          className="absolute right-0 top-[calc(100%+6px)] z-50 w-64 rounded-xl border border-strong bg-surface p-1.5"
        >
          {hasResults ? (
            <>
              {pageHits.length > 0 ? (
                <p className="px-2.5 pb-1 pt-1.5 text-[10px] text-subtle">Разделы</p>
              ) : null}
              {pageHits.map((page) => (
                <button
                  key={page.to}
                  type="button"
                  role="option"
                  aria-selected={false}
                  onMouseDown={(event) => event.preventDefault()}
                  onClick={() => go(page.to)}
                  className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs text-foreground hover:bg-surface-3 focus-visible:bg-surface-3"
                >
                  <Search className="size-3.5 text-subtle" aria-hidden />
                  {page.label}
                </button>
              ))}
              {projectHits.length > 0 ? (
                <p className="px-2.5 pb-1 pt-1.5 text-[10px] text-subtle">Проекты</p>
              ) : null}
              {projectHits.map((project) => (
                <button
                  key={project.id}
                  type="button"
                  role="option"
                  aria-selected={false}
                  onMouseDown={(event) => event.preventDefault()}
                  onClick={() => go(ROUTES.workspace, project.id)}
                  className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs text-foreground hover:bg-surface-3 focus-visible:bg-surface-3"
                >
                  <FolderKanban className="size-3.5 text-subtle" aria-hidden />
                  <span className="truncate">{project.name}</span>
                </button>
              ))}
            </>
          ) : (
            <p className="px-2.5 py-2 text-[11px] text-subtle">Ничего не найдено</p>
          )}
        </div>
      ) : null}
    </div>
  );
}
