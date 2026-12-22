import { ArrowRight, Blocks, ShieldCheck } from "lucide-react";
import { Link, Navigate, useSearchParams } from "react-router";

import { CompetitorDiscoverySettings } from "@/components/settings/competitor-discovery-settings";
import { ProviderSpendCard } from "@/components/settings/provider-spend-card";
import { RetentionCard } from "@/components/settings/retention-card";
import { Button } from "@/components/ui/button";
import { ROUTES, routeTo } from "@/lib/routes";

const LEGACY_SERVICE_TABS = ["serpapi", "keysso", "semrush", "llm"];

export function SettingsPage() {
  const [searchParams] = useSearchParams();
  const legacyTab = searchParams.get("tab");

  if (legacyTab && LEGACY_SERVICE_TABS.includes(legacyTab)) {
    const projectParam = Number(searchParams.get("project"));
    const project =
      Number.isInteger(projectParam) && projectParam > 0 ? projectParam : null;
    return <Navigate to={routeTo(ROUTES.modules, { project, tab: legacyTab })} replace />;
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-2xl text-base leading-relaxed text-muted-foreground nav:text-xs">
          Прикладные настройки панели: хранение истории, автопоиск конкурентов, расписание
          мониторинга и лимиты расходов. Ключи и подключения провайдеров — в разделе «Модули».
        </p>
        <div className="flex items-center gap-2 rounded-lg border border-border bg-surface-2 px-3 py-2 text-[11px] text-muted-foreground">
          <ShieldCheck className="size-4 text-success" aria-hidden />
          Секреты не попадают в клиентский лог
        </div>
      </div>

      <section className="panel flex flex-col gap-3 p-5 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-start gap-3">
          <div className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-border bg-surface-2">
            <Blocks className="size-4 text-subtle" strokeWidth={1.75} aria-hidden />
          </div>
          <div>
            <h2 className="font-display text-sm font-semibold text-foreground">
              Модули провайдеров
            </h2>
            <p className="mt-0.5 max-w-xl text-xs leading-relaxed text-muted-foreground">
              SerpAPI, Keys.so, SemRush и LLM настраиваются в разделе «Модули»: ключи, адреса
              API, модель и проверка подключения.
            </p>
          </div>
        </div>
        <Button asChild variant="secondary" size="sm" className="shrink-0">
          <Link to={ROUTES.modules}>
            Перейти к модулям
            <ArrowRight />
          </Link>
        </Button>
      </section>

      <RetentionCard />
      <CompetitorDiscoverySettings />
      <ProviderSpendCard />
    </div>
  );
}
