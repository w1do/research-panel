import { CalendarClock, Database, Loader2, Network, Save, Settings2, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { ErrorState } from "@/components/common/error-state";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { useAppSettings, useUpdateAppSettings } from "@/api/hooks/use-settings";
import { getErrorMessage } from "@/lib/errors";
import { formatDateTime } from "@/lib/format";

const PROXY_PATTERN = /^(https?|socks5h?):\/\/\S+$/;

export function RetentionCard() {
  const appSettings = useAppSettings();
  const updateSettings = useUpdateAppSettings();
  const [days, setDays] = useState("30");
  const [proxyUrl, setProxyUrl] = useState("");
  const [proxyError, setProxyError] = useState<string | null>(null);

  useEffect(() => {
    if (appSettings.data) setDays(String(appSettings.data.retention_days));
  }, [appSettings.data]);

  const data = appSettings.data;
  const isBusy = updateSettings.isPending;

  const handleSaveRetention = async () => {
    const parsed = Number(days);
    if (!Number.isInteger(parsed) || parsed < 1 || parsed > 3650) {
      toast.error("Укажите целое число от 1 до 3650");
      return;
    }
    try {
      await updateSettings.mutateAsync({ retention_days: parsed });
      toast.success("Политика хранения обновлена", { description: `${parsed} дней` });
    } catch (error) {
      toast.error(getErrorMessage(error));
    }
  };

  const handleSaveProxy = async () => {
    const value = proxyUrl.trim();
    if (!value) {
      setProxyError("Введите адрес прокси");
      return;
    }
    if (!PROXY_PATTERN.test(value)) {
      setProxyError("Нужен URL со схемой http, https, socks5 или socks5h");
      return;
    }
    setProxyError(null);
    try {
      await updateSettings.mutateAsync({ pages_proxy_url: value });
      setProxyUrl("");
      toast.success("Прокси страниц сохранён");
    } catch (error) {
      toast.error(getErrorMessage(error));
    }
  };

  const handleDeleteProxy = async () => {
    setProxyError(null);
    try {
      await updateSettings.mutateAsync({ pages_proxy_url: null });
      setProxyUrl("");
      toast.success("Прокси страниц удалён");
    } catch (error) {
      toast.error(getErrorMessage(error));
    }
  };

  return (
    <section className="glass-panel overflow-hidden">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-white/[0.06] px-5 py-4">
        <div className="flex items-start gap-3">
          <div className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-white/[0.08] bg-white/[0.03]">
            <Settings2 className="size-4 text-primary" />
          </div>
          <div>
            <h3 className="font-display text-sm font-semibold text-foreground">Приложение</h3>
            <p className="mt-0.5 max-w-2xl text-xs leading-relaxed text-muted-foreground">
              Хранение истории, прокси для загрузки страниц и расписание мониторинга.
            </p>
          </div>
        </div>
        {data?.updated_at ? (
          <p className="text-[11px] text-muted-foreground/60">
            обновлено {formatDateTime(data.updated_at)}
          </p>
        ) : null}
      </div>

      <div className="space-y-6 p-5">
        {appSettings.isLoading ? (
          <div className="space-y-3">
            <Skeleton className="h-16 w-full" />
            <Skeleton className="h-16 w-full" />
          </div>
        ) : appSettings.error ? (
          <ErrorState error={appSettings.error} onRetry={() => void appSettings.refetch()} />
        ) : data ? (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] px-4 py-3">
                <p className="flex items-center gap-1.5 text-[10px] uppercase tracking-[0.14em] text-muted-foreground/60">
                  <CalendarClock className="size-3" />
                  Расписание мониторинга
                </p>
                <p className="mt-1.5 text-sm font-medium text-foreground">
                  Ежедневно в {data.monitoring_schedule} · {data.timezone}
                </p>
              </div>
              <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] px-4 py-3">
                <p className="flex items-center gap-1.5 text-[10px] uppercase tracking-[0.14em] text-muted-foreground/60">
                  <Database className="size-3" />
                  Хранение истории
                </p>
                <div className="mt-1.5 flex items-end gap-2">
                  <div className="w-24">
                    <Label htmlFor="retention-days" className="sr-only">
                      Дней хранения
                    </Label>
                    <Input
                      id="retention-days"
                      type="number"
                      min={1}
                      max={3650}
                      value={days}
                      onChange={(event) => setDays(event.target.value)}
                      disabled={isBusy}
                      className="h-9 tabular-nums"
                    />
                  </div>
                  <span className="pb-2 text-xs text-muted-foreground">дней</span>
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    className="ml-auto h-9"
                    onClick={() => void handleSaveRetention()}
                    disabled={isBusy}
                  >
                    {updateSettings.isPending ? (
                      <Loader2 className="size-3.5 animate-spin" />
                    ) : (
                      <Save className="size-3.5" />
                    )}
                    Сохранить
                  </Button>
                </div>
              </div>
            </div>

            <div className="space-y-3 border-t border-white/[0.06] pt-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="flex items-center gap-1.5 text-sm font-medium text-foreground">
                    <Network className="size-4 text-primary" />
                    Прокси страниц
                  </p>
                  <p className="mt-0.5 text-xs text-muted-foreground">
                    Для загрузки тайтлов и дескрипшенов вне основного сервиса.
                  </p>
                </div>
                <p className="font-mono text-xs text-muted-foreground">
                  {data.has_pages_proxy
                    ? (data.pages_proxy_url_masked ?? "задан")
                    : "не задан"}
                </p>
              </div>

              <div className="flex flex-col gap-2 sm:flex-row sm:items-start">
                <div className="min-w-0 flex-1 space-y-1">
                  <Label htmlFor="pages-proxy" className="sr-only">
                    Новый прокси страниц
                  </Label>
                  <Input
                    id="pages-proxy"
                    value={proxyUrl}
                    onChange={(event) => {
                      setProxyUrl(event.target.value);
                      if (proxyError) setProxyError(null);
                    }}
                    placeholder={
                      data.has_pages_proxy
                        ? "Новый прокси (пусто — не менять)"
                        : "http://proxy:8080"
                    }
                    className="font-mono text-xs"
                    aria-invalid={Boolean(proxyError)}
                  />
                  {proxyError ? (
                    <p className="text-xs text-destructive">{proxyError}</p>
                  ) : (
                    <p className="text-[11px] text-muted-foreground">
                      http, https, socks5 или socks5h. Секрет не показывается после сохранения.
                    </p>
                  )}
                </div>
                <div className="flex gap-2">
                  <Button
                    type="button"
                    variant="secondary"
                    onClick={() => void handleSaveProxy()}
                    disabled={isBusy}
                  >
                    {updateSettings.isPending ? (
                      <Loader2 className="size-4 animate-spin" />
                    ) : (
                      <Save />
                    )}
                    Задать
                  </Button>
                  {data.has_pages_proxy ? (
                    <Button
                      type="button"
                      variant="ghost"
                      className="text-muted-foreground hover:text-destructive"
                      onClick={() => void handleDeleteProxy()}
                      disabled={isBusy}
                    >
                      <Trash2 />
                      Удалить
                    </Button>
                  ) : null}
                </div>
              </div>
            </div>
          </>
        ) : null}
      </div>
    </section>
  );
}
