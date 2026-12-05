import { zodResolver } from "@hookform/resolvers/zod";
import {
  AlertCircle,
  CheckCircle2,
  Clock3,
  Eye,
  EyeOff,
  KeyRound,
  Loader2,
  Network,
  PlugZap,
  RefreshCw,
  Save,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { ConfirmDialog } from "@/components/common/confirm-dialog";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { useLlmModels, useTestService, useUpdateService } from "@/api/hooks/use-settings";
import type {
  LlmModel,
  ServiceCheck,
  ServiceSetting,
  ServiceUpdatePayload,
} from "@/api/types";
import { DEFAULT_MODEL, SERVICE_META } from "@/lib/constants";
import { getErrorMessage } from "@/lib/errors";
import { formatDateTime, formatModelName } from "@/lib/format";
import { applyApiFieldErrors } from "@/lib/forms";
import { cn } from "@/lib/utils";

const serviceSchema = z.object({
  api_key: z.string().max(512, "Ключ длиннее 512 символов"),
  base_url: z
    .string()
    .max(500, "Слишком длинный URL")
    .refine(
      (value) => value === "" || /^https?:\/\/\S+$/.test(value),
      "Нужен абсолютный URL http(s)",
    ),
  proxy_url: z
    .string()
    .max(1024, "Прокси-URL длиннее 1024 символов")
    .refine(
      (value) => value === "" || /^(https?|socks5h?):\/\/\S+$/.test(value),
      "Прокси должен быть URL со схемой http, https, socks5 или socks5h",
    ),
  model: z.string().max(120, "Слишком длинное имя модели"),
  enabled: z.boolean(),
});

type ServiceFormValues = z.infer<typeof serviceSchema>;

const RESULT_STYLES = {
  ok: {
    icon: CheckCircle2,
    className: "border-success/25 bg-success/[0.06] text-success",
  },
  warning: {
    icon: AlertCircle,
    className: "border-warning/25 bg-warning/[0.06] text-warning",
  },
  error: {
    icon: AlertCircle,
    className: "border-destructive/25 bg-destructive/[0.06] text-destructive",
  },
} as const;

function checkVariant(status: ServiceCheck["status"]): "success" | "warning" | "danger" {
  if (status === "ok") return "success";
  if (status === "warning") return "warning";
  return "danger";
}

function checkLabel(status: ServiceCheck["status"]): string {
  if (status === "ok") return "Успешно";
  if (status === "warning") return "Предупреждение";
  return "Ошибка";
}

function toDefaults(setting: ServiceSetting, defaultModel: string): ServiceFormValues {
  return {
    api_key: "",
    base_url: setting.base_url ?? "",
    proxy_url: "",
    model: setting.model ?? defaultModel,
    enabled: setting.enabled,
  };
}

export function ServiceSettingsForm({ setting }: { setting: ServiceSetting }) {
  const meta = SERVICE_META[setting.service];
  const isLlm = setting.service === "llm";
  const defaultBaseUrl = setting.default_base_url;
  const defaultModel = setting.default_model ?? DEFAULT_MODEL;
  const [showKey, setShowKey] = useState(false);
  const [testResult, setTestResult] = useState<ServiceCheck | null>(null);
  const [forceManualModel, setForceManualModel] = useState(false);
  const [keyDeleteOpen, setKeyDeleteOpen] = useState(false);
  const updateService = useUpdateService();
  const testService = useTestService();
  const modelsQuery = useLlmModels(isLlm);
  const models = modelsQuery.data ?? [];

  const form = useForm<ServiceFormValues>({
    resolver: zodResolver(serviceSchema),
    defaultValues: toDefaults(setting, defaultModel),
  });

  useEffect(() => {
    form.reset(toDefaults(setting, defaultModel));
    // Секреты не префиллятся; сбрасываем форму только при смене сервиса.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [setting.service, form]);

  const baseUrlValue = form.watch("base_url");
  const modelValue = form.watch("model");
  const manualModel =
    isLlm &&
    (forceManualModel || modelsQuery.isError || (modelsQuery.isSuccess && models.length === 0));
  const modelsError = modelsQuery.error ? getErrorMessage(modelsQuery.error) : null;

  const modelOptions: LlmModel[] =
    modelValue && !models.some((model) => model.id === modelValue)
      ? [{ id: modelValue, name: formatModelName(modelValue) }, ...models]
      : models;

  const runPatch = async (payload: ServiceUpdatePayload, successMessage: string) => {
    if (Object.keys(payload).length === 0) {
      toast.info("Нет изменений для сохранения");
      return null;
    }
    try {
      const updated = await updateService.mutateAsync({
        service: setting.service,
        payload,
      });
      setTestResult(null);
      if ("api_key" in payload || "clear_api_key" in payload) form.setValue("api_key", "");
      if ("proxy_url" in payload) form.setValue("proxy_url", "");
      if ("base_url" in payload) {
        form.setValue("base_url", updated.base_url ?? defaultBaseUrl);
      }
      if ("model" in payload) form.setValue("model", updated.model ?? defaultModel);
      if ("enabled" in payload) form.setValue("enabled", updated.enabled);
      toast.success(successMessage, { description: setting.title });
      return updated;
    } catch (error) {
      const applied = applyApiFieldErrors(error, form.setError);
      if (!applied) toast.error(getErrorMessage(error));
      return null;
    }
  };

  const onSubmit = form.handleSubmit(async (values) => {
    const payload: ServiceUpdatePayload = {};
    if (values.api_key.trim()) payload.api_key = values.api_key.trim();
    if (values.base_url.trim() !== setting.base_url) {
      payload.base_url = values.base_url.trim() || null;
    }
    if (values.proxy_url.trim()) payload.proxy_url = values.proxy_url.trim();
    if (isLlm && values.model.trim() !== (setting.model ?? defaultModel)) {
      payload.model = values.model.trim() || null;
    }
    if (values.enabled !== setting.enabled) payload.enabled = values.enabled;

    if (Object.keys(payload).length === 0) {
      toast.info("Нет изменений для сохранения");
      return;
    }

    await runPatch(payload, "Настройки сохранены");
  });

  const handleTest = async () => {
    setTestResult(null);
    const values = form.getValues();
    const overrides: Record<string, string> = {};
    if (values.api_key.trim()) overrides.api_key = values.api_key.trim();
    if (values.base_url.trim() && values.base_url.trim() !== setting.base_url) {
      overrides.base_url = values.base_url.trim();
    }
    if (values.proxy_url.trim()) overrides.proxy_url = values.proxy_url.trim();
    if (isLlm && values.model.trim() && values.model.trim() !== (setting.model ?? defaultModel)) {
      overrides.model = values.model.trim();
    }

    try {
      const result = await testService.mutateAsync({
        service: setting.service,
        overrides: Object.keys(overrides).length > 0 ? overrides : undefined,
      });
      setTestResult(result);
    } catch (error) {
      setTestResult({
        service: setting.service,
        status: "error",
        code: null,
        message: getErrorMessage(error),
        checked_at: new Date().toISOString(),
        latency_ms: 0,
      });
    }
  };

  const handleClearKey = async () => {
    const updated = await runPatch({ clear_api_key: true }, "Ключ удалён");
    if (updated) setKeyDeleteOpen(false);
  };

  const handleClearProxy = async () => {
    const updated = await runPatch({ proxy_url: null }, "Прокси удалён");
    if (updated) form.setValue("proxy_url", "");
  };

  const handleResetBaseUrl = async () => {
    const updated = await runPatch({ base_url: null }, "Base URL сброшен");
    if (updated) form.setValue("base_url", updated.base_url ?? defaultBaseUrl);
  };

  const handleResetModel = async () => {
    await runPatch({ model: null }, "Модель сброшена на стандартную");
  };

  const isBusy = updateService.isPending || testService.isPending;
  const resultStyle = testResult ? RESULT_STYLES[testResult.status] : null;
  const ResultIcon = resultStyle?.icon;
  const lastCheck = setting.last_check;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="font-display text-base font-semibold text-foreground">{setting.title}</h3>
            <Badge variant={setting.configured ? "success" : "warning"}>
              {setting.configured ? "Настроен" : "Не настроен"}
            </Badge>
            <Badge variant={setting.enabled ? "info" : "secondary"}>
              {setting.enabled ? "Включён" : "Отключён"}
            </Badge>
            {isLlm && setting.model ? (
              <Badge variant="outline" className="font-normal">
                {formatModelName(setting.model)}
              </Badge>
            ) : null}
          </div>
          <p className="mt-1.5 max-w-xl text-sm leading-relaxed text-muted-foreground">
            {meta.description}
          </p>
        </div>
        <div className="space-y-1.5">
          <div className="rounded-lg border border-white/[0.07] bg-black/20 px-3 py-2">
            <p className="text-[10px] uppercase tracking-[0.14em] text-muted-foreground/60">
              Сохранённый ключ
            </p>
            <div className="mt-1 flex items-center gap-2">
              <p className="flex items-center gap-1.5 font-mono text-xs text-foreground/80">
                <KeyRound className="size-3 text-muted-foreground" />
                {setting.api_key_masked ?? "не задан"}
              </p>
              {setting.has_key ? (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="h-6 px-1.5 text-[10px] text-muted-foreground hover:text-destructive"
                  onClick={() => setKeyDeleteOpen(true)}
                  disabled={isBusy}
                >
                  Удалить ключ
                </Button>
              ) : null}
            </div>
          </div>
          {setting.has_proxy ? (
            <div className="rounded-lg border border-white/[0.07] bg-black/20 px-3 py-2">
              <p className="text-[10px] uppercase tracking-[0.14em] text-muted-foreground/60">
                Прокси
              </p>
              <p className="mt-1 flex items-center gap-1.5 font-mono text-xs text-foreground/80">
                <Network className="size-3 text-muted-foreground" />
                {setting.proxy_url_masked ?? "задан"}
              </p>
            </div>
          ) : null}
        </div>
      </div>

      {setting.warning ? (
        <div className="flex items-start gap-2 rounded-lg border border-warning/25 bg-warning/[0.05] px-3 py-2.5 text-xs text-warning">
          <AlertCircle className="mt-0.5 size-4 shrink-0" />
          <p className="leading-relaxed">{setting.warning}</p>
        </div>
      ) : null}

      {lastCheck ? (
        <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
          <div className="flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
            <Clock3 className="size-3.5" />
            <span>Последняя проверка: {formatDateTime(lastCheck.checked_at)}</span>
            {lastCheck.code ? (
              <Badge variant="outline" className="font-mono text-[10px]">
                {lastCheck.code}
              </Badge>
            ) : null}
            <span className="tabular-nums">{lastCheck.latency_ms} мс</span>
          </div>
          <div className="mt-1.5 flex flex-wrap items-center gap-2">
            <Badge variant={checkVariant(lastCheck.status)}>{checkLabel(lastCheck.status)}</Badge>
            <span className="text-xs text-muted-foreground">{lastCheck.message}</span>
          </div>
        </div>
      ) : null}

      <form onSubmit={onSubmit} className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-2">
            <Label htmlFor={`${setting.service}-key`}>API-ключ</Label>
            <div className="relative">
              <Input
                id={`${setting.service}-key`}
                type={showKey ? "text" : "password"}
                autoComplete="off"
                placeholder={setting.has_key ? "Оставьте пустым, чтобы не менять" : "Введите ключ"}
                className="pr-10 font-mono text-xs"
                {...form.register("api_key")}
              />
              <button
                type="button"
                onClick={() => setShowKey((value) => !value)}
                className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1.5 text-muted-foreground/60 transition-colors hover:text-foreground"
                aria-label={showKey ? "Скрыть ключ" : "Показать ключ"}
              >
                {showKey ? <EyeOff className="size-3.5" /> : <Eye className="size-3.5" />}
              </button>
            </div>
            {form.formState.errors.api_key ? (
              <p className="text-xs text-destructive">{form.formState.errors.api_key.message}</p>
            ) : null}
          </div>

          <div className="space-y-2">
            <div className="flex items-center justify-between gap-2">
              <Label htmlFor={`${setting.service}-url`}>Base URL</Label>
              <button
                type="button"
                onClick={() => void handleResetBaseUrl()}
                disabled={isBusy}
                className="text-[10px] text-muted-foreground underline-offset-4 transition-colors hover:text-primary hover:underline"
              >
                Сбросить на стандартный
              </button>
            </div>
            <Input
              id={`${setting.service}-url`}
              placeholder={defaultBaseUrl}
              className="font-mono text-xs"
              {...form.register("base_url")}
            />
            <p className="text-[11px] text-muted-foreground">
              По умолчанию: <span className="font-mono">{defaultBaseUrl}</span>
            </p>
            {!baseUrlValue.trim() ? (
              <p className="text-[11px] text-warning">
                Пустое значение сбросит адрес на стандартный при сохранении.
              </p>
            ) : null}
            {form.formState.errors.base_url ? (
              <p className="text-xs text-destructive">{form.formState.errors.base_url.message}</p>
            ) : null}
          </div>

          <div className="space-y-2">
            <div className="flex items-center justify-between gap-2">
              <Label htmlFor={`${setting.service}-proxy`}>Proxy URL</Label>
              {setting.has_proxy ? (
                <button
                  type="button"
                  onClick={() => void handleClearProxy()}
                  disabled={isBusy}
                  className="text-[10px] text-muted-foreground underline-offset-4 transition-colors hover:text-destructive hover:underline"
                >
                  Удалить прокси
                </button>
              ) : null}
            </div>
            <Input
              id={`${setting.service}-proxy`}
              placeholder={setting.has_proxy ? "Новый прокси (пусто — не менять)" : "http://proxy:8080"}
              className="font-mono text-xs"
              {...form.register("proxy_url")}
            />
            <p className="text-[11px] text-muted-foreground">
              http, https, socks5 или socks5h. Пустое поле не меняет прокси.
            </p>
            {form.formState.errors.proxy_url ? (
              <p className="text-xs text-destructive">{form.formState.errors.proxy_url.message}</p>
            ) : null}
          </div>

          {isLlm ? (
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <Label htmlFor={`${setting.service}-model`}>Модель</Label>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => void handleResetModel()}
                    disabled={isBusy}
                    className="text-[10px] text-muted-foreground underline-offset-4 transition-colors hover:text-primary hover:underline"
                  >
                    По умолчанию ({formatModelName(defaultModel)})
                  </button>
                  <label className="flex items-center gap-1.5 text-[10px] text-muted-foreground">
                    <Switch
                      checked={manualModel}
                      onCheckedChange={setForceManualModel}
                      aria-label="Ввести модель вручную"
                      disabled={
                        modelsQuery.isError ||
                        (modelsQuery.isSuccess && models.length === 0) ||
                        modelsQuery.isLoading
                      }
                      className="h-4 w-7 [&>span]:size-3 data-[state=checked]:[&>span]:translate-x-[14px]"
                    />
                    вручную
                  </label>
                </div>
              </div>
              <Controller
                control={form.control}
                name="model"
                render={({ field }) =>
                  modelsQuery.isLoading ? (
                    <Skeleton className="h-10 w-full" />
                  ) : manualModel ? (
                    <Input
                      id={`${setting.service}-model`}
                      aria-label="Модель"
                      value={field.value}
                      onChange={field.onChange}
                      placeholder={defaultModel}
                      className="font-mono text-xs"
                    />
                  ) : (
                    <Select value={field.value} onValueChange={field.onChange}>
                      <SelectTrigger id={`${setting.service}-model`} aria-label="Модель">
                        <SelectValue placeholder="Выберите модель" />
                      </SelectTrigger>
                      <SelectContent className="max-h-80">
                        {modelOptions.map((model) => (
                          <SelectItem key={model.id} value={model.id}>
                            {model.name === model.id ? model.id : `${model.name} (${model.id})`}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  )
                }
              />
              {modelsError ? (
                <p className="text-[11px] leading-relaxed text-warning">
                  Не удалось загрузить список моделей: {modelsError}. Введите модель вручную.
                </p>
              ) : modelsQuery.isSuccess && models.length === 0 ? (
                <p className="text-[11px] text-warning">
                  Провайдер не вернул модели. Введите модель вручную.
                </p>
              ) : (
                <p className="text-[11px] text-muted-foreground">
                  Отображается как{" "}
                  <span className="text-foreground/80">{formatModelName(modelValue || defaultModel)}</span>
                  . Меняется без перезапуска.
                </p>
              )}
              {form.formState.errors.model ? (
                <p className="text-xs text-destructive">{form.formState.errors.model.message}</p>
              ) : null}
            </div>
          ) : (
            <div className="flex items-end">
              <p className="rounded-lg border border-white/[0.06] bg-white/[0.02] px-3 py-2 text-[11px] leading-relaxed text-muted-foreground">
                {meta.hint}
              </p>
            </div>
          )}
        </div>

        <div className="flex items-center justify-between gap-4 rounded-xl border border-white/[0.07] bg-white/[0.02] px-4 py-3">
          <div>
            <p className="text-sm font-medium text-foreground">Использовать сервис</p>
            <p className="mt-0.5 text-xs text-muted-foreground">
              Отключённый источник пропускается при прогонах.
            </p>
          </div>
          <Controller
            control={form.control}
            name="enabled"
            render={({ field }) => (
              <Switch
                checked={field.value}
                onCheckedChange={field.onChange}
                aria-label={`Использовать ${setting.title}`}
              />
            )}
          />
        </div>

        {testResult && resultStyle && ResultIcon ? (
          <div
            role="status"
            className={cn(
              "flex items-start gap-2.5 rounded-lg border px-3 py-2.5 text-xs",
              resultStyle.className,
            )}
          >
            <ResultIcon className="mt-0.5 size-4 shrink-0" />
            <div className="flex-1 space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant={checkVariant(testResult.status)}>{checkLabel(testResult.status)}</Badge>
                {testResult.code ? (
                  <Badge variant="outline" className="font-mono text-[10px]">
                    {testResult.code}
                  </Badge>
                ) : null}
                <span className="tabular-nums opacity-80">{testResult.latency_ms} мс</span>
              </div>
              <p className="leading-relaxed">{testResult.message}</p>
            </div>
          </div>
        ) : null}

        <div className="flex flex-col-reverse gap-2 border-t border-white/[0.06] pt-4 sm:flex-row sm:items-center sm:justify-between">
          <p className="flex items-center gap-1.5 text-[11px] text-muted-foreground/60">
            <ShieldCheck className="size-3.5" />
            Ключи и прокси хранятся в зашифрованном виде и не возвращаются в открытом виде.
          </p>
          <div className="flex gap-2">
            <Button
              type="button"
              variant="secondary"
              onClick={() => void handleTest()}
              disabled={isBusy}
            >
              {testService.isPending ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <PlugZap />
              )}
              Проверить соединение
            </Button>
            <Button type="submit" disabled={isBusy}>
              {updateService.isPending ? <Loader2 className="size-4 animate-spin" /> : <Save />}
              Сохранить
            </Button>
          </div>
        </div>
      </form>

      <div className="flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground/60">
        <RefreshCw className="size-3" />
        Изменения применяются к следующим запросам без перезапуска сервисов.
        {setting.has_key ? (
          <span className="inline-flex items-center gap-1">
            <Trash2 className="size-3" />
            Удаление ключа требует подтверждения.
          </span>
        ) : null}
      </div>

      <ConfirmDialog
        open={keyDeleteOpen}
        onOpenChange={setKeyDeleteOpen}
        title="Удалить API-ключ?"
        description={
          <span>
            Ключ сервиса <span className="text-foreground">{setting.title}</span> будет удалён.
            Источник станет недоступен, пока вы не зададите новый ключ.
          </span>
        }
        confirmLabel="Удалить ключ"
        onConfirm={() => void handleClearKey()}
        isLoading={updateService.isPending}
      />
    </div>
  );
}
