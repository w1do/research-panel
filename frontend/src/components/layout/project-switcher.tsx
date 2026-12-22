import { FolderKanban } from "lucide-react";

import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import type { Project } from "@/api/types";
import { cn } from "@/lib/utils";

interface ProjectSwitcherProps {
  projects: Project[];
  projectId: number | null;
  isLoading: boolean;
  onChange: (id: number) => void;
  className?: string;
}

export function ProjectSwitcher({
  projects,
  projectId,
  isLoading,
  onChange,
  className,
}: ProjectSwitcherProps) {
  if (isLoading) return <Skeleton className={className ?? "h-8 w-36 rounded-full"} />;

  if (projects.length === 0) {
    return (
      <div className="flex h-8 items-center gap-1.5 rounded-full border border-border bg-surface-2 px-3 text-[11px] text-subtle">
        <FolderKanban className="size-3.5" />
        Нет проектов
      </div>
    );
  }

  return (
    <Select
      value={projectId !== null ? String(projectId) : undefined}
      onValueChange={(value) => onChange(Number(value))}
    >
      <SelectTrigger
        aria-label="Проект"
        className={cn(
          "h-8 w-24 gap-1.5 rounded-full border-strong bg-surface-2 px-2.5 text-xs sm:w-52 sm:px-3 xl:w-64",
          className,
        )}
      >
        <span className="flex min-w-0 items-center gap-1.5">
          <FolderKanban className="size-3.5 shrink-0 text-subtle" aria-hidden />
          <SelectValue placeholder="Проект" />
        </span>
      </SelectTrigger>
      <SelectContent align="end" className="w-64">
        {projects.map((project) => (
          <SelectItem key={project.id} value={String(project.id)}>
            <span className="flex w-full items-center justify-between gap-3">
              <span className="truncate">{project.name}</span>
              <span className="text-[10px] tabular-nums text-subtle">
                {project.queries.length}
              </span>
            </span>
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
