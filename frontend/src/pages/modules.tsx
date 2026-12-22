import { Blocks, PowerOff, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router";

import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { TableSkeleton } from "@/components/common/skeletons";
import { ActiveRoles } from "@/components/modules/active-roles";
import { ModuleCard } from "@/components/modules/module-card";
import { ModuleSettingsForm } from "@/components/modules/module-settings-form";
import { useModules } from "@/api/hooks/use-modules";

export function ModulesPage() {
  const modulesQuery = useModules();
  const [searchParams] = useSearchParams();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const modules = modulesQuery.data?.items ?? [];
  const requestedId = searchParams.get("tab");
  const activeId =
    selectedId ??
    (modules.some((module) => module.id === requestedId) ? requestedId : modules[0]?.id ?? null);
  const selected = modules.find((module) => module.id === activeId) ?? null;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-2xl text-base leading-relaxed text-muted-foreground nav:text-xs">
          Провайдеры выдачи, спроса, ключей и LLM подключаются модулями. Ключи хранятся
          зашифрованными и отдаются только в маскированном виде.
        </p>
        <div className="flex items-center gap-2 rounded-lg border border-border bg-surface-2 px-3 py-2 text-[11px] text-muted-foreground">
          <ShieldCheck className="size-4 text-success" aria-hidden />
          Секреты не попадают в клиентский лог
        </div>
      </div>

      {modulesQuery.error ? (
        <ErrorState error={modulesQuery.error} onRetry={() => void modulesQuery.refetch()} />
      ) : modulesQuery.isLoading ? (
        <div className="panel p-5">
          <TableSkeleton rows={4} />
        </div>
      ) : modules.length === 0 ? (
        <EmptyState
          icon={Blocks}
          title="Модули не найдены"
          description="Бэкенд не вернул ни одного модуля провайдеров."
        />
      ) : (
        <>
          <ActiveRoles modules={modules} />

          <div className="grid gap-4 lg:grid-cols-[minmax(0,360px)_minmax(0,1fr)]">
            <div className="space-y-3">
              {modules.map((module) => (
                <ModuleCard
                  key={module.id}
                  module={module}
                  selected={module.id === activeId}
                  onSelect={() => setSelectedId(module.id)}
                />
              ))}
            </div>

            {selected ? (
              <section className="panel p-5">
                <div className="flex items-start gap-3">
                  <div className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-border bg-surface-2">
                    <Blocks className="size-4 text-subtle" strokeWidth={1.75} aria-hidden />
                  </div>
                  <div>
                    <h2 className="font-display text-base font-semibold text-foreground">
                      Настройки модуля {selected.name}
                    </h2>
                    <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
                      {selected.description}
                    </p>
                  </div>
                </div>

                {selected.cooldown_until ? (
                  <p className="mt-4 rounded-xl border border-warning/25 bg-warning/[0.05] px-3 py-2.5 text-xs text-warning">
                    Модуль на паузе после ошибки до {selected.cooldown_until}.
                  </p>
                ) : null}

                {selected.enabled ? (
                  <div className="mt-4">
                    <ModuleSettingsForm key={selected.id} module={selected} />
                  </div>
                ) : (
                  <div
                    role="status"
                    className="mt-4 flex items-start gap-2 rounded-xl border border-border bg-surface-2 px-4 py-3 text-xs text-muted-foreground"
                  >
                    <PowerOff className="mt-0.5 size-4 shrink-0 text-subtle" aria-hidden />
                    <div>
                      <p className="font-medium text-foreground">
                        Модуль выключен — настройки недоступны
                      </p>
                      <p className="mt-0.5 leading-relaxed">
                        Включите модуль переключателем, чтобы изменить подключение и ключи.
                      </p>
                    </div>
                  </div>
                )}
              </section>
            ) : null}
          </div>
        </>
      )}
    </div>
  );
}
