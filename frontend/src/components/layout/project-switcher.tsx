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
  if (isLoading) return <Skeleton className={className ?? "h-9 w-52"} />;

  if (projects.length === 0) {
    return (
      <div className="flex h-9 items-center gap-2 rounded-lg border border-dashed border-white/10 px-3 text-xs text-muted-foreground">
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
      <SelectTrigger className={className ?? "h-9 w-56 border-white/[0.08] bg-white/[0.03] text-sm"}>
        <span className="flex min-w-0 items-center gap-2">
          <FolderKanban className="size-3.5 shrink-0 text-primary" />
          <SelectValue placeholder="Выберите проект" />
        </span>
      </SelectTrigger>
      <SelectContent align="end" className="w-64">
        {projects.map((project) => (
          <SelectItem key={project.id} value={String(project.id)}>
            <span className="flex w-full items-center justify-between gap-3">
              <span className="truncate">{project.name}</span>
              <span className="text-[11px] tabular-nums text-muted-foreground">
                {project.queries.length}
              </span>
            </span>
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}
