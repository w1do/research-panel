import { AlertCircle, CheckCircle2, Loader2, PlugZap, Settings2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { useTestModule, useUpdateModule } from "@/api/hooks/use-modules";
import type { Module, ModuleCheckStatus, ModuleState, ModuleTestResult } from "@/api/types";
import { MODULE_CAPABILITY_LABELS } from "@/lib/constants";
import { getErrorMessage } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

type BadgeVariant = "success" | "warning" | "danger" | "secondary";

const STATE_META: Record<ModuleState, { label: string; variant: BadgeVariant }> = {
  ok: { label: "Работает", variant: "success" },
  paused: { label: "Выключен", variant: "secondary" },
  unconfigured: { label: "Не настроен", variant: "warning" },
  error: { label: "Ошибка", variant: "danger" },
};

const CHECK_META: Record<
  ModuleCheckStatus,
  { label: string; variant: BadgeVariant; className: string }
> = {
  ok: {
    label: "Успешно",
    variant: "success",
    className: "border-success/25 bg-success/[0.06] text-success",
  },
  warning: {
    label: "Предупреждение",
    variant: "warning",
    className: "border-warning/25 bg-warning/[0.06] text-warning",
  },
  error: {
    label: "Ошибка",
    variant: "danger",
    className: "border-destructive/25 bg-destructive/[0.06] text-destructive",
  },
};

interface ModuleCardProps {
  module: Module;
  selected: boolean;
  onSelect: () => void;
}

export function ModuleCard({ module, selected, onSelect }: ModuleCardProps) {
  const updateModule = useUpdateModule();
  const testModule = useTestModule();
  const [testResult, setTestResult] = useState<ModuleTestResult | null>(null);

  const stateMeta =
    module.state === "paused" && module.enabled
      ? { label: "На паузе", variant: "secondary" as BadgeVariant }
      : STATE_META[module.state];

  const handleToggle = async (enabled: boolean) => {
    try {
      await updateModule.mutateAsync({ id: module.id, payload: { enabled } });
      toast.success(enabled ? "Модуль включён" : "Модуль выключен", {
        description: module.name,
      });
    } catch (error) {
      toast.error(getErrorMessage(error));
    }
  };

  const handleTest = async () => {
    setTestResult(null);
    try {
      const result = await testModule.mutateAsync(module.id);
      setTestResult(result);
    } catch (error) {
      setTestResult({ status: "error", message: getErrorMessage(error), latency_ms: 0 });
    }
  };

  const checkMeta = testResult ? CHECK_META[testResult.status] : null;
  const CheckIcon =
    testResult?.status === "ok"
      ? CheckCircle2
      : AlertCircle;

  return (
    <article
      className={cn(
        "panel p-4 transition-colors",
        selected ? "border-white/40 bg-surface-2" : "hover:border-strong",
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-semibold text-foreground">{module.name}</h3>
            <Badge variant={stateMeta.variant}>
              <span className="size-1.5 rounded-full bg-current" aria-hidden />
              {stateMeta.label}
            </Badge>
          </div>
          <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">
            {module.description}
          </p>
        </div>
        <Switch
          checked={module.enabled}
          onCheckedChange={(checked) => void handleToggle(checked)}
          disabled={updateModule.isPending}
          aria-label={`Включить модуль ${module.name}`}
        />
      </div>

      <div className="mt-3 flex flex-wrap gap-1.5">
        {module.capabilities.map((capability) => (
          <Badge key={capability} variant="outline" className="font-normal">
            {MODULE_CAPABILITY_LABELS[capability] ?? capability}
          </Badge>
        ))}
      </div>

      {module.cooldown_until ? (
        <p className="mt-2 text-[11px] text-warning">
          Пауза до {formatDateTime(module.cooldown_until)}
        </p>
      ) : null}

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button
          type="button"
          variant={selected ? "default" : "secondary"}
          size="sm"
          onClick={onSelect}
          aria-pressed={selected}
          aria-label={`Настроить модуль ${module.name}`}
        >
          <Settings2 />
          Настроить
        </Button>
        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={() => void handleTest()}
          disabled={testModule.isPending}
          aria-label={`Проверить модуль ${module.name}`}
        >
          {testModule.isPending ? (
            <Loader2 className="animate-spin" />
          ) : (
            <PlugZap />
          )}
          Проверить
        </Button>
      </div>

      {testResult && checkMeta ? (
        <div
          role="status"
          className={cn(
            "mt-3 flex items-start gap-2 rounded-lg border px-3 py-2 text-[11px]",
            checkMeta.className,
          )}
        >
          <CheckIcon className="mt-0.5 size-3.5 shrink-0" aria-hidden />
          <div className="min-w-0 flex-1 space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant={checkMeta.variant}>{checkMeta.label}</Badge>
              <span className="tabular-nums opacity-80">{testResult.latency_ms} мс</span>
            </div>
            <p className="leading-relaxed">{testResult.message}</p>
          </div>
        </div>
      ) : module.last_check ? (
        <div className="mt-3 rounded-lg border border-border bg-control px-3 py-2 text-[11px] text-muted-foreground">
          <div className="flex flex-wrap items-center gap-2">
            <span>Последняя проверка: {formatDateTime(module.last_check.checked_at)}</span>
            <span className="tabular-nums">{module.last_check.latency_ms} мс</span>
          </div>
          <p className="mt-1 leading-relaxed">{module.last_check.message}</p>
        </div>
      ) : null}
    </article>
  );
}
