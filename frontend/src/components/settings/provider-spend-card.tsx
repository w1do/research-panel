import { AlertTriangle, Gauge, Loader2, Save } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { useAppSettings, useUpdateAppSettings } from "@/api/hooks/use-settings";
import { useSpendSummary } from "@/api/hooks/use-spend";
import type { ProviderSpend } from "@/api/types";
import { ErrorState } from "@/components/common/error-state";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { getErrorMessage } from "@/lib/errors";
import { formatNumber } from "@/lib/format";
import { spendOperationLabel } from "@/lib/semrush";

const PROVIDERS = ["serpapi", "keysso", "semrush", "llm"] as const;
const TITLES: Record<string, string> = {
  serpapi: "SerpAPI",
  keysso: "Keys.so",
  semrush: "SemRush",
  llm: "LLM",
};

function spendStateLabel(spend: ProviderSpend): string {
  if (spend.state === "unlimited") return "Без лимита";
  if (spend.state === "blocked") return "Лимит исчерпан";
  if (spend.state === "warning") return "Близко к лимиту";
  return "В норме";
}

export function ProviderSpendCard() {
  const appSettings = useAppSettings();
  const spend = useSpendSummary();
  const updateSettings = useUpdateAppSettings();
  const [limits, setLimits] = useState<Record<string, string>>({});
  const [warnPercent, setWarnPercent] = useState("80");
  const data = appSettings.data;

  useEffect(() => {
    if (!data) return;
    setLimits(
      Object.fromEntries(
        PROVIDERS.map((provider) => [
          provider,
          (data.provider_spend_limits ?? {})[provider] === undefined
            ? ""
            : String((data.provider_spend_limits ?? {})[provider]),
        ]),
      ),
    );
    setWarnPercent(String(data.provider_spend_warn_percent ?? 80));
  }, [data]);

  const save = async () => {
    if (!data) return;
    const parsed: Record<string, number> = {};
    for (const provider of PROVIDERS) {
      const raw = limits[provider]?.trim() ?? "";
      if (!raw) continue;
      const value = Number(raw);
      if (!Number.isFinite(value) || value < 0) {
        toast.error(`Лимит ${TITLES[provider]} должен быть числом от 0`);
        return;
      }
      parsed[provider] = value;
    }
    const percent = Number(warnPercent);
    if (!Number.isInteger(percent) || percent < 1 || percent > 99) {
      toast.error("Порог предупреждения должен быть целым числом от 1 до 99");
      return;
    }
    try {
      await updateSettings.mutateAsync({
        provider_spend_limits: parsed,
        provider_spend_warn_percent: percent,
      });
      toast.success("Лимиты расходов сохранены");
    } catch (error) {
      toast.error(getErrorMessage(error));
    }
  };

  return (
    <section className="panel overflow-hidden">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border px-5 py-4">
        <div className="flex items-start gap-3">
          <div className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-border bg-surface-2">
            <Gauge className="size-4 text-subtle" />
          </div>
          <div>
            <h3 className="font-display text-sm font-semibold text-foreground">Расходы провайдеров</h3>
            <p className="mt-0.5 max-w-2xl text-xs leading-relaxed text-muted-foreground">
              Кредиты за текущий месяц UTC и лимиты. Предупреждение отправляется на заданном пороге,
              при исчерпании запросы блокируются.
            </p>
          </div>
        </div>
        <Button
          type="button"
          size="sm"
          variant="secondary"
          onClick={() => void save()}
          disabled={updateSettings.isPending || !data}
        >
          {updateSettings.isPending ? <Loader2 className="size-3.5 animate-spin" /> : <Save className="size-3.5" />}
          Сохранить лимиты
        </Button>
      </div>

      <div className="space-y-5 p-5">
        {spend.isLoading || appSettings.isLoading ? (
          <Skeleton className="h-28 w-full" />
        ) : spend.error ? (
          <ErrorState error={spend.error} onRetry={() => void spend.refetch()} />
        ) : spend.data ? (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-3 text-[11px] text-muted-foreground">
              <span>Период: {spend.data.period}</span>
              <span>Порог: {spend.data.warn_percent}%</span>
            </div>
            {spend.data.providers.map((item) => {
              const percent = item.percent ?? 0;
              const bar = Math.min(100, Math.max(0, percent));
              const color =
                item.state === "blocked"
                  ? "bg-destructive"
                  : item.state === "warning"
                    ? "bg-warning"
                    : "bg-primary";
              const providerRates = appSettings.data?.provider_spend_rates?.[item.provider] ?? {};
              return (
                <div key={item.provider} className="space-y-1.5">
                  <div className="flex flex-wrap items-baseline justify-between gap-2 text-xs">
                    <span className="font-medium text-foreground">{TITLES[item.provider] ?? item.provider}</span>
                    <span className="tabular-nums text-muted-foreground">
                      {formatNumber(item.credits)} / {item.limit === null ? "∞" : formatNumber(item.limit)} кредитов
                      {" · "}
                      {spendStateLabel(item)}
                    </span>
                  </div>
                  <div
                    className="relative h-2 overflow-hidden rounded-full bg-surface-3"
                    role="progressbar"
                    aria-label={`Расходы ${TITLES[item.provider] ?? item.provider}`}
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={Math.round(percent)}
                  >
                    <div className={`h-full rounded-full ${color}`} style={{ width: `${bar}%` }} />
                    {item.limit !== null ? (
                      <>
                        <span
                          className="absolute top-0 h-full w-px bg-warning/80"
                          style={{ left: `${spend.data.warn_percent}%` }}
                        />
                        <span className="absolute right-0 top-0 h-full w-px bg-destructive/80" />
                      </>
                    ) : null}
                  </div>
                  {item.by_operation.length > 0 ? (
                    <ul className="mt-1 space-y-1">
                      {item.by_operation.map((operation) => {
                        const code = operation.operation ?? "request";
                        const rate = providerRates[code];
                        return (
                          <li
                            key={code}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-control px-2.5 py-1.5 text-[11px]"
                          >
                            <span className="text-muted-foreground">
                              {spendOperationLabel(code)}
                            </span>
                            <span className="tabular-nums text-foreground">
                              {operation.requests} запр. · {formatNumber(operation.credits)} кред.
                              {rate !== undefined ? ` · ставка ${rate}` : ""}
                            </span>
                          </li>
                        );
                      })}
                    </ul>
                  ) : null}
                </div>
              );
            })}
          </div>
        ) : null}

        <div className="grid gap-3 border-t border-border pt-4 sm:grid-cols-2 xl:grid-cols-5">
          {PROVIDERS.map((provider) => (
            <div key={provider} className="space-y-1.5">
              <Label htmlFor={`spend-limit-${provider}`}>{TITLES[provider]}, кредитов</Label>
              <Input
                id={`spend-limit-${provider}`}
                type="number"
                min={0}
                value={limits[provider] ?? ""}
                placeholder="без лимита"
                onChange={(event) =>
                  setLimits((current) => ({ ...current, [provider]: event.target.value }))
                }
                disabled={updateSettings.isPending}
                className="tabular-nums"
              />
            </div>
          ))}
          <div className="space-y-1.5">
            <Label htmlFor="spend-warn-percent">Порог предупреждения, %</Label>
            <Input
              id="spend-warn-percent"
              type="number"
              min={1}
              max={99}
              value={warnPercent}
              onChange={(event) => setWarnPercent(event.target.value)}
              disabled={updateSettings.isPending}
              className="tabular-nums"
            />
          </div>
        </div>
        {data && Object.keys(data.provider_spend_rates ?? {}).length > 0 ? (
          <div className="space-y-2 border-t border-border pt-4">
            <p className="flex items-start gap-1.5 text-[11px] leading-relaxed text-muted-foreground">
              <AlertTriangle className="mt-0.5 size-3 shrink-0" />
              Ставки SemRush указаны в units SemRush, остальные провайдеры — в своих кредитах.
              Ставки переопределяются в provider_spend_rates через PATCH /api/settings/app.
            </p>
            {Object.entries(data.provider_spend_rates ?? {}).flatMap(([provider, rates]) => {
              const entries = Object.entries(rates).filter(([operation]) =>
                provider === "semrush" ? operation.startsWith("v4_") : false,
              );
              if (entries.length === 0) return [];
              return (
                <div key={provider} className="space-y-1.5">
                  <p className="text-[11px] font-medium text-foreground">
                    {TITLES[provider] ?? provider} v4
                  </p>
                  <div className="grid gap-1 sm:grid-cols-2 xl:grid-cols-3">
                    {entries.map(([operation, rate]) => (
                      <div
                        key={operation}
                        className="flex items-center justify-between gap-2 rounded-lg border border-border bg-control px-2.5 py-1.5 text-[11px]"
                      >
                        <span className="text-muted-foreground">
                          {spendOperationLabel(operation)}
                        </span>
                        <span className="tabular-nums text-foreground">{rate} units</span>
                      </div>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        ) : null}
      </div>
    </section>
  );
}
