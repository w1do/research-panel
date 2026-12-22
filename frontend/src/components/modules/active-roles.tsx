import { AlertTriangle, Layers } from "lucide-react";

import type { Module } from "@/api/types";
import { MODULE_CAPABILITIES, MODULE_CAPABILITY_LABELS } from "@/lib/constants";
import { cn } from "@/lib/utils";

export function ActiveRoles({ modules }: { modules: Module[] }) {
  const enabled = modules.filter((module) => module.enabled);
  const coverage = MODULE_CAPABILITIES.map((capability) => ({
    capability,
    label: MODULE_CAPABILITY_LABELS[capability],
    names: enabled
      .filter((module) => module.capabilities.includes(capability))
      .map((module) => module.name),
  }));
  const uncovered = coverage.filter((item) => item.names.length === 0);

  return (
    <section className="panel p-5">
      <div className="flex items-start gap-3">
        <div className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-border bg-surface-2">
          <Layers className="size-4 text-subtle" strokeWidth={1.75} aria-hidden />
        </div>
        <div>
          <h2 className="font-display text-sm font-semibold text-foreground">Активные роли</h2>
          <p className="mt-0.5 max-w-2xl text-xs leading-relaxed text-muted-foreground">
            Роли, которые сейчас покрыты включёнными модулями. Если роль не покрыта, часть
            отчёта не соберётся.
          </p>
        </div>
      </div>

      <div className="mt-4 grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
        {coverage.map((item) => (
          <div
            key={item.capability}
            className="rounded-xl border border-border bg-surface-2 px-3 py-2.5"
          >
            <p className="text-[10px] text-subtle">{item.label}</p>
            <p
              className={cn(
                "mt-1 text-xs leading-relaxed",
                item.names.length > 0 ? "text-foreground" : "text-warning",
              )}
            >
              {item.names.length > 0 ? item.names.join(", ") : "Нет модуля"}
            </p>
          </div>
        ))}
      </div>

      {uncovered.length > 0 ? (
        <div
          role="alert"
          className="mt-3 flex items-start gap-2 rounded-xl border border-warning/25 bg-warning/[0.05] px-3 py-2.5 text-xs text-warning"
        >
          <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
          <p className="leading-relaxed">
            Не покрыты роли: {uncovered.map((item) => item.label).join(", ")}. Включите модуль
            с нужной ролью, чтобы получать полные данные.
          </p>
        </div>
      ) : null}
    </section>
  );
}
