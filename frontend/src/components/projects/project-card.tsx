import {
  AlertTriangle,
  ArrowUpRight,
  Globe2,
  Languages,
  MapPin,
  MoreHorizontal,
  Pencil,
  Search,
  Swords,
  Trash2,
} from "lucide-react";
import type { CSSProperties } from "react";
import { Link } from "react-router";

import { RunStatusBadge } from "@/components/common/status-badge";
import { useRegions } from "@/api/hooks/use-regions";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Switch } from "@/components/ui/switch";
import type { Project } from "@/api/types";
import { COMPETITOR_LIMITS } from "@/lib/constants";
import { ROUTES, routeTo } from "@/lib/routes";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

interface ProjectCardProps {
  project: Project;
  onEdit: () => void;
  onDelete: () => void;
  onToggleMonitoring: (enabled: boolean) => void;
  isTogglingMonitoring?: boolean;
  className?: string;
  style?: CSSProperties;
}

export function ProjectCard({
  project,
  onEdit,
  onDelete,
  onToggleMonitoring,
  isTogglingMonitoring = false,
  className,
  style,
}: ProjectCardProps) {
  const regionsQuery = useRegions();
  const regionLabel =
    regionsQuery.data?.find((region) => region.code === project.region)?.label ?? project.region;
  const location = [project.city, regionLabel].filter(Boolean).join(", ");
  const competitorsReady = project.competitors_ready;
  const monitoringId = `monitoring-${project.id}`;

  return (
    <article
      className={cn(
        "group relative flex flex-col overflow-hidden rounded-2xl border border-white/[0.07] bg-white/[0.022] p-5 backdrop-blur-xl transition-all duration-300 hover:-translate-y-0.5 hover:border-primary/25 hover:bg-white/[0.035] hover:shadow-[0_24px_60px_-40px_hsl(var(--primary)/0.65)]",
        className,
      )}
      style={style}
    >
      <div
        className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-white/15 to-transparent opacity-0 transition-opacity group-hover:opacity-100"
        aria-hidden
      />

      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <Link
            to={routeTo(ROUTES.research, { project: project.id })}
            className="group/link inline-flex items-center gap-1.5"
          >
            <h3 className="truncate font-display text-[17px] font-semibold tracking-[-0.02em] text-foreground">
              {project.name}
            </h3>
            <ArrowUpRight className="size-3.5 shrink-0 text-muted-foreground/0 transition-all group-hover/link:text-primary" />
          </Link>
          {project.site_domain ? (
            <p className="mt-1 flex items-center gap-1.5 font-mono text-[11px] text-primary/80">
              <Globe2 className="size-3" />
              {project.site_domain}
            </p>
          ) : null}
          <p className="mt-1 line-clamp-2 min-h-[2.5rem] text-[13px] leading-relaxed text-muted-foreground">
            {project.description || "Описание не задано"}
          </p>
        </div>

        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button
              variant="ghost"
              size="icon"
              className="-mr-1 -mt-1 size-8 shrink-0 text-muted-foreground"
              aria-label={`Действия с проектом ${project.name}`}
            >
              <MoreHorizontal />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem asChild>
              <Link to={routeTo(ROUTES.research, { project: project.id })}>
                <Search />
                Открыть поиск
              </Link>
            </DropdownMenuItem>
            <DropdownMenuItem asChild>
              <Link to={routeTo(ROUTES.competitors, { project: project.id })}>
                <Swords />
                Конкуренты
              </Link>
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem onSelect={onEdit}>
              <Pencil />
              Редактировать
            </DropdownMenuItem>
            <DropdownMenuItem
              onSelect={onDelete}
              className="text-destructive focus:text-destructive"
            >
              <Trash2 />
              Удалить проект
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>

      {project.warnings.length > 0 ? (
        <div className="mt-3 space-y-1">
          {project.warnings.slice(0, 2).map((warning) => (
            <p
              key={warning}
              className="flex items-start gap-1.5 text-[11px] leading-relaxed text-warning/90"
              title={warning}
            >
              <AlertTriangle className="mt-0.5 size-3 shrink-0" />
              <span className="line-clamp-2">{warning}</span>
            </p>
          ))}
        </div>
      ) : null}

      <div className="mt-4 space-y-1.5 text-xs text-muted-foreground">
        <span className="flex items-center gap-1.5">
          <MapPin className="size-3.5 shrink-0 text-muted-foreground/70" />
          <span className="truncate">{location || "Регион не задан"}</span>
        </span>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span className="inline-flex items-center gap-1.5">
            <Globe2 className="size-3.5 text-muted-foreground/70" />
            {project.search_engine === "yandex" ? "Яндекс" : "Google"}
            <span className="text-muted-foreground/40">·</span>
            {project.device === "mobile" ? "mobile" : "desktop"}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <Languages className="size-3.5 text-muted-foreground/70" />
            {(project.language || "—").toUpperCase()}
          </span>
        </div>
      </div>

      <div className="mt-5 grid grid-cols-2 divide-x divide-white/[0.06] rounded-xl border border-white/[0.06] bg-black/20">
        <div className="px-3.5 py-3">
          <p className="text-[11px] uppercase tracking-[0.12em] text-muted-foreground/70">
            Запросы
          </p>
          <p className="mt-1 font-display text-lg font-semibold tabular-nums text-foreground">
            {project.queries.length}
          </p>
        </div>
        <div className="px-3.5 py-3">
          <div className="flex items-center justify-between gap-2">
            <p className="text-[11px] uppercase tracking-[0.12em] text-muted-foreground/70">
              Конкуренты
            </p>
            <Badge variant={competitorsReady ? "success" : "warning"} className="px-1.5 py-0 text-[10px]">
              {competitorsReady ? "готово" : `< ${COMPETITOR_LIMITS.min}`}
            </Badge>
          </div>
          <p className="mt-1 font-display text-lg font-semibold tabular-nums text-foreground">
            {project.competitors_count}
            <span className="ml-1 text-xs font-normal text-muted-foreground">
              / {COMPETITOR_LIMITS.max}
            </span>
          </p>
        </div>
      </div>

      <div className="mt-4 flex items-center justify-between gap-3 border-t border-white/[0.06] pt-4">
        <div className="min-w-0">
          <p className="text-[11px] uppercase tracking-[0.12em] text-muted-foreground/60">
            Последний прогон
          </p>
          <div className="mt-1.5 flex min-w-0 flex-wrap items-center gap-2">
            {project.last_run ? (
              <>
                <RunStatusBadge status={project.last_run.status} />
                <span className="truncate text-[11px] text-muted-foreground">
                  {formatDateTime(project.last_run.finished_at ?? project.last_run.started_at)}
                </span>
              </>
            ) : (
              <span className="text-xs text-muted-foreground">Ещё не запускался</span>
            )}
          </div>
        </div>

        <label
          htmlFor={monitoringId}
          className="flex shrink-0 cursor-pointer flex-col items-end gap-1.5"
        >
          <span className="text-[11px] uppercase tracking-[0.12em] text-muted-foreground/70">
            Мониторинг
          </span>
          <span className="flex items-center gap-2">
            {isTogglingMonitoring ? (
              <span className="size-3.5 animate-spin rounded-full border border-primary/40 border-t-primary" />
            ) : (
              <Switch
                id={monitoringId}
                checked={project.monitoring_enabled}
                onCheckedChange={onToggleMonitoring}
                disabled={isTogglingMonitoring}
                aria-label={`Мониторинг проекта ${project.name}`}
              />
            )}
          </span>
        </label>
      </div>
    </article>
  );
}
