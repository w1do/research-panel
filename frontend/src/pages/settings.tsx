import { Cpu, KeyRound, Search, Settings2, ShieldCheck } from "lucide-react";

import { useSearchParams } from "react-router";

import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { TableSkeleton } from "@/components/common/skeletons";
import { CompetitorDiscoverySettings } from "@/components/settings/competitor-discovery-settings";
import { ProviderSpendCard } from "@/components/settings/provider-spend-card";
import { RetentionCard } from "@/components/settings/retention-card";
import { ServiceSettingsForm } from "@/components/settings/service-settings-form";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useServiceSettings } from "@/api/hooks/use-settings";
import type { ServiceName } from "@/api/types";

const TABS: { value: ServiceName; label: string; icon: typeof Search }[] = [
  { value: "serpapi", label: "SerpAPI", icon: Search },
  { value: "keysso", label: "Keys.so", icon: KeyRound },
  { value: "semrush", label: "SemRush", icon: Settings2 },
  { value: "llm", label: "LLM", icon: Cpu },
];

export function SettingsPage() {
  const servicesQuery = useServiceSettings();
  const [searchParams, setSearchParams] = useSearchParams();
  const settings = servicesQuery.data ?? [];
  const tabParam = searchParams.get("tab");
  const activeTab = TABS.some((tab) => tab.value === tabParam) ? tabParam : "serpapi";

  const handleTabChange = (value: string) => {
    setSearchParams(
      (previous) => {
        const next = new URLSearchParams(previous);
        next.set("tab", value);
        return next;
      },
      { replace: true },
    );
  };

  return (
    <div className="space-y-6">
      <header className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="eyebrow">Настройки</p>
          <h2 className="page-title mt-1.5">Сервисы и доступы</h2>
          <p className="mt-2 max-w-xl text-sm leading-relaxed text-muted-foreground">
            Ключи SerpAPI, Keys.so, SemRush и LLM хранятся зашифрованными и
            отдаются только в маскированном виде.
          </p>
        </div>
        <div className="flex items-center gap-2 rounded-lg border border-white/[0.07] bg-white/[0.02] px-3 py-2 text-[11px] text-muted-foreground">
          <ShieldCheck className="size-4 text-success" />
          Секреты не попадают в клиентский лог
        </div>
      </header>

      {servicesQuery.error ? (
        <ErrorState error={servicesQuery.error} onRetry={() => void servicesQuery.refetch()} />
      ) : (
        <Tabs value={activeTab ?? "serpapi"} onValueChange={handleTabChange} className="w-full">
          <TabsList className="h-auto w-full justify-start overflow-x-auto p-1 scrollbar-none">
            {TABS.map((tab) => (
              <TabsTrigger key={tab.value} value={tab.value} className="gap-2 px-3.5 py-2">
                <tab.icon className="size-3.5" />
                {tab.label}
              </TabsTrigger>
            ))}
          </TabsList>

          {TABS.map((tab) => {
            const setting = settings.find((item) => item.service === tab.value);
            return (
              <TabsContent key={tab.value} value={tab.value}>
                <div className="glass-panel p-5 sm:p-6">
                  {servicesQuery.isLoading ? (
                    <TableSkeleton rows={6} />
                  ) : setting ? (
                    <ServiceSettingsForm key={setting.service} setting={setting} />
                  ) : (
                    <EmptyState
                      icon={tab.icon}
                      title="Сервис не настроен"
                      description="Бэкенд не вернул конфигурацию этого сервиса. Проверьте соединение и повторите попытку."
                      compact
                    />
                  )}
                </div>
              </TabsContent>
            );
          })}
        </Tabs>
      )}

      <RetentionCard />
      <CompetitorDiscoverySettings />
      <ProviderSpendCard />
    </div>
  );
}
