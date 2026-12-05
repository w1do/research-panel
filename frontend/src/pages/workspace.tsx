import { Activity, FolderKanban, Plus, Search, Swords } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/common/confirm-dialog";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { ProjectCardsSkeleton } from "@/components/common/skeletons";
import { ProjectCard } from "@/components/projects/project-card";
import { ProjectFormDialog } from "@/components/projects/project-form-dialog";
import { Button } from "@/components/ui/button";
import { useDeleteProject, useToggleProjectMonitoring } from "@/api/hooks/use-projects";
import type { Project } from "@/api/types";
import { useProjectContext } from "@/hooks/use-project-context";
import { getErrorMessage } from "@/lib/errors";

export function WorkspacePage() {
  const { projects, isLoading, error, refetch, setProjectId } = useProjectContext();
  const [formOpen, setFormOpen] = useState(false);
  const [editingProjectId, setEditingProjectId] = useState<number | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Project | null>(null);
  const editingProject =
    editingProjectId !== null
      ? (projects.find((project) => project.id === editingProjectId) ?? null)
      : null;
  const deleteProject = useDeleteProject();
  const toggleMonitoring = useToggleProjectMonitoring();

  const monitoringCount = projects.filter((project) => project.monitoring_enabled).length;
  const totalQueries = projects.reduce((sum, project) => sum + project.queries.length, 0);
  const totalCompetitors = projects.reduce(
    (sum, project) => sum + project.competitors_count,
    0,
  );

  const stats = [
    {
      label: "Проектов",
      value: projects.length,
      hint: "в рабочем пространстве",
      icon: FolderKanban,
    },
    {
      label: "На мониторинге",
      value: monitoringCount,
      hint: "ежедневный снимок в 00:00",
      icon: Activity,
    },
    {
      label: "Ключевых запросов",
      value: totalQueries,
      hint: "во всех проектах",
      icon: Search,
    },
    {
      label: "Конкурентов",
      value: totalCompetitors,
      hint: "в реестрах проектов",
      icon: Swords,
    },
  ];

  const openCreate = () => {
    setEditingProjectId(null);
    setFormOpen(true);
  };

  const openEdit = (project: Project) => {
    setEditingProjectId(project.id);
    setFormOpen(true);
  };

  const handleToggleMonitoring = (project: Project, enabled: boolean) => {
    toggleMonitoring.mutate(
      { projectId: project.id, enabled },
      {
        onSuccess: () => {
          toast.success(
            enabled ? "Мониторинг включён" : "Мониторинг приостановлен",
            { description: project.name },
          );
        },
        onError: (mutationError) => toast.error(getErrorMessage(mutationError)),
      },
    );
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await deleteProject.mutateAsync(deleteTarget.id);
      toast.success("Проект удалён", { description: deleteTarget.name });
      setDeleteTarget(null);
    } catch (mutationError) {
      toast.error(getErrorMessage(mutationError));
    }
  };

  return (
    <div className="space-y-7">
      <header className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="eyebrow">Workspace</p>
          <h2 className="page-title mt-1.5">Проекты</h2>
          <p className="mt-2 max-w-xl text-sm leading-relaxed text-muted-foreground">
            Параметры поиска, ключевые запросы и конкуренты для каждого направления.
            Выберите проект, чтобы посмотреть последний срез или запустить ресерч.
          </p>
        </div>
        <Button onClick={openCreate} className="shrink-0">
          <Plus />
          Новый проект
        </Button>
      </header>

      {error ? (
        <ErrorState error={error} onRetry={refetch} />
      ) : isLoading ? (
        <ProjectCardsSkeleton />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
            {stats.map((stat) => (
              <div
                key={stat.label}
                className="surface flex items-center gap-3 px-4 py-3.5"
              >
                <div className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-white/[0.07] bg-white/[0.03]">
                  <stat.icon className="size-4 text-primary" />
                </div>
                <div className="min-w-0">
                  <p className="text-[11px] uppercase tracking-[0.12em] text-muted-foreground/70">
                    {stat.label}
                  </p>
                  <p className="mt-0.5 flex items-baseline gap-2">
                    <span className="font-display text-lg font-semibold tabular-nums text-foreground">
                      {stat.value}
                    </span>
                    <span className="truncate text-[11px] text-muted-foreground/70">
                      {stat.hint}
                    </span>
                  </p>
                </div>
              </div>
            ))}
          </div>

          {projects.length === 0 ? (
            <EmptyState
              icon={FolderKanban}
              title="Пока нет проектов"
              description="Создайте первый проект: укажите название и ключевые запросы. Регион, город и поисковую систему можно настроить сразу."
              action={
                <Button onClick={openCreate}>
                  <Plus />
                  Создать проект
                </Button>
              }
            />
          ) : (
            <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
              {projects.map((project, index) => (
                <ProjectCard
                  key={project.id}
                  project={project}
                  className="animate-fade-up"
                  onEdit={() => openEdit(project)}
                  onDelete={() => setDeleteTarget(project)}
                  onToggleMonitoring={(enabled) => handleToggleMonitoring(project, enabled)}
                  isTogglingMonitoring={
                    toggleMonitoring.isPending &&
                    toggleMonitoring.variables?.projectId === project.id
                  }
                  style={{ animationDelay: `${Math.min(index, 8) * 35}ms` }}
                />
              ))}
            </div>
          )}
        </>
      )}

      <ProjectFormDialog
        open={formOpen}
        onOpenChange={setFormOpen}
        project={editingProject}
        onSaved={(saved) => {
          if (editingProjectId === null) setProjectId(saved.id);
          setEditingProjectId(null);
        }}
      />

      <ConfirmDialog
        open={deleteTarget !== null}
        onOpenChange={(openState) => {
          if (!openState) setDeleteTarget(null);
        }}
        title="Удалить проект?"
        description={
          <span>
            Проект «{deleteTarget?.name}», его конкуренты и история прогонов будут
            удалены без возможности восстановления.
          </span>
        }
        onConfirm={() => void handleDelete()}
        isLoading={deleteProject.isPending}
      />
    </div>
  );
}
