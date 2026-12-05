import { useCallback, useEffect } from "react";
import { useSearchParams } from "react-router";

import { useProjects } from "@/api/hooks/use-projects";
import type { Project } from "@/api/types";
import { readStoredProjectId, storeProjectId } from "@/lib/project-storage";

interface ProjectContext {
  projects: Project[];
  project: Project | null;
  projectId: number | null;
  isLoading: boolean;
  error: Error | null;
  refetch: () => void;
  setProjectId: (id: number) => void;
}

function parseId(value: string | null): number | null {
  if (!value) return null;
  const parsed = Number(value);
  return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
}

/**
 * Текущий проект хранится в URL (?project=) и дублируется в localStorage.
 */
export function useProjectContext(): ProjectContext {
  const { data: projects, isLoading, error, refetch } = useProjects();
  const [searchParams, setSearchParams] = useSearchParams();

  const urlProjectId = parseId(searchParams.get("project"));
  const storedProjectId = readStoredProjectId();
  const list = projects ?? [];

  const project =
    list.find((item) => item.id === urlProjectId) ??
    list.find((item) => item.id === storedProjectId) ??
    list[0] ??
    null;

  useEffect(() => {
    if (!project) return;
    if (urlProjectId !== project.id) {
      setSearchParams(
        (previous) => {
          const next = new URLSearchParams(previous);
          next.set("project", String(project.id));
          return next;
        },
        { replace: true },
      );
    }
    storeProjectId(project.id);
  }, [project, urlProjectId, setSearchParams]);

  const setProjectId = useCallback(
    (id: number) => {
      setSearchParams((previous) => {
        const next = new URLSearchParams(previous);
        if (next.get("project") !== String(id)) {
          next.delete("run");
        }
        next.set("project", String(id));
        return next;
      });
      storeProjectId(id);
    },
    [setSearchParams],
  );

  return {
    projects: list,
    project,
    projectId: project?.id ?? null,
    isLoading,
    error: error ?? null,
    refetch: () => {
      void refetch();
    },
    setProjectId,
  };
}
