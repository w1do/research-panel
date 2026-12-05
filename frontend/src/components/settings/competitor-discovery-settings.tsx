import { Loader2, Radar, Save } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useAppSettings, useUpdateAppSettings } from "@/api/hooks/use-settings";
import type { AppSettingsUpdate } from "@/api/types";
import { getErrorMessage } from "@/lib/errors";

const DOMAIN_PATTERN = /^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/i;

interface Values {
  domains: string;
  threshold: string;
  serpKeywords: string;
  minSources: string;
  portalPages: string;
  portalVis: string;
}

function normalizeDomains(value: string): string[] {
  return [...new Set(value.split("\n").map((item) => item.trim().toLowerCase()).filter(Boolean))];
}

function sameList(left: string[], right: string[]): boolean {
  return JSON.stringify([...left].sort()) === JSON.stringify([...right].sort());
}

export function CompetitorDiscoverySettings() {
  const appSettings = useAppSettings();
  const updateSettings = useUpdateAppSettings();
  const data = appSettings.data;
  const [values, setValues] = useState<Values>({
    domains: "",
    threshold: "0.5",
    serpKeywords: "20",
    minSources: "2",
    portalPages: "100000",
    portalVis: "50000",
  });
  const [errors, setErrors] = useState<Record<string, string>>({});

  useEffect(() => {
    if (!data) return;
    setValues({
      domains: data.competitor_exclude_domains.join("\n"),
      threshold: String(data.competitor_autoadd_threshold),
      serpKeywords: String(data.competitor_serp_keywords),
      minSources: String(data.competitor_min_sources),
      portalPages: String(data.competitor_portal_pagesinindex),
      portalVis: String(data.competitor_portal_vis),
    });
    setErrors({});
  }, [data]);

  const setField = (field: keyof Values, value: string) => {
    setValues((current) => ({ ...current, [field]: value }));
    if (errors[field]) setErrors((current) => ({ ...current, [field]: "" }));
  };

  const handleSave = async () => {
    if (!data) return;
    const domains = normalizeDomains(values.domains);
    const nextErrors: Record<string, string> = {};
    const invalid = domains.filter((domain) => !DOMAIN_PATTERN.test(domain));
    if (invalid.length > 0) nextErrors.domains = `Проверьте домены: ${invalid.join(", ")}`;

    const threshold = Number(values.threshold.replace(",", "."));
    if (!Number.isFinite(threshold) || threshold < 0 || threshold > 1) {
      nextErrors.threshold = "Нужно число от 0 до 1";
    }
    const serpKeywords = Number(values.serpKeywords);
    if (!Number.isInteger(serpKeywords) || serpKeywords < 1 || serpKeywords > 200) {
      nextErrors.serpKeywords = "Целое число от 1 до 200";
    }
    const minSources = Number(values.minSources);
    if (!Number.isInteger(minSources) || minSources < 1 || minSources > 3) {
      nextErrors.minSources = "Целое число от 1 до 3";
    }
    const portalPages = Number(values.portalPages);
    if (!Number.isInteger(portalPages) || portalPages < 0) {
      nextErrors.portalPages = "Целое число от 0";
    }
    const portalVis = Number(values.portalVis);
    if (!Number.isInteger(portalVis) || portalVis < 0) {
      nextErrors.portalVis = "Целое число от 0";
    }
    if (Object.keys(nextErrors).length > 0) {
      setErrors(nextErrors);
      return;
    }

    const payload: AppSettingsUpdate = {};
    if (!sameList(domains, data.competitor_exclude_domains)) {
      payload.competitor_exclude_domains = domains;
    }
    if (threshold !== data.competitor_autoadd_threshold) {
      payload.competitor_autoadd_threshold = threshold;
    }
    if (serpKeywords !== data.competitor_serp_keywords) {
      payload.competitor_serp_keywords = serpKeywords;
    }
    if (minSources !== data.competitor_min_sources) {
      payload.competitor_min_sources = minSources;
    }
    if (portalPages !== data.competitor_portal_pagesinindex) {
      payload.competitor_portal_pagesinindex = portalPages;
    }
    if (portalVis !== data.competitor_portal_vis) {
      payload.competitor_portal_vis = portalVis;
    }

    if (Object.keys(payload).length === 0) {
      toast.info("Нет изменений для сохранения");
      return;
    }

    try {
      await updateSettings.mutateAsync(payload);
      toast.success("Автоподбор конкурентов обновлён");
    } catch (error) {
      toast.error(getErrorMessage(error));
    }
  };

  return (
    <section className="glass-panel overflow-hidden">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-white/[0.06] px-5 py-4">
        <div className="flex items-start gap-3">
          <div className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-white/[0.08] bg-white/[0.03]">
            <Radar className="size-4 text-primary" />
          </div>
          <div>
            <h3 className="font-display text-sm font-semibold text-foreground">
              Автоподбор конкурентов
            </h3>
            <p className="mt-0.5 max-w-2xl text-xs leading-relaxed text-muted-foreground">
              Какие домены исключать и насколько строго отбирать кандидатов в автоматический
              реестр.
            </p>
          </div>
        </div>
        <Button
          type="button"
          variant="secondary"
          size="sm"
          onClick={() => void handleSave()}
          disabled={updateSettings.isPending || !data}
        >
          {updateSettings.isPending ? <Loader2 className="size-3.5 animate-spin" /> : <Save className="size-3.5" />}
          Сохранить
        </Button>
      </div>

      <div className="space-y-5 p-5">
        <div className="space-y-2">
          <Label htmlFor="competitor-exclude-domains">Исключаемые домены</Label>
          <Textarea
            id="competitor-exclude-domains"
            value={values.domains}
            onChange={(event) => setField("domains", event.target.value)}
            placeholder={"vk.com\nyoutube.com\nsub.example.com"}
            className="min-h-24 font-mono text-xs"
            disabled={updateSettings.isPending}
            aria-invalid={Boolean(errors.domains)}
          />
          <p className="text-[11px] text-muted-foreground">
            По одному домену на строку. Поддомены исключаются вместе с доменом.
          </p>
          {errors.domains ? <p className="text-xs text-destructive">{errors.domains}</p> : null}
        </div>

        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          <div className="space-y-2">
            <Label htmlFor="competitor-threshold">Порог авто-добавления</Label>
            <Input
              id="competitor-threshold"
              type="number"
              min={0}
              max={1}
              step={0.05}
              value={values.threshold}
              onChange={(event) => setField("threshold", event.target.value)}
              disabled={updateSettings.isPending}
              aria-invalid={Boolean(errors.threshold)}
            />
            <p className="text-[11px] text-muted-foreground">От 0 до 1; выше — строже отбор.</p>
            {errors.threshold ? <p className="text-xs text-destructive">{errors.threshold}</p> : null}
          </div>
          <div className="space-y-2">
            <Label htmlFor="competitor-serp-keywords">Ключей для SERP</Label>
            <Input
              id="competitor-serp-keywords"
              type="number"
              min={1}
              max={200}
              value={values.serpKeywords}
              onChange={(event) => setField("serpKeywords", event.target.value)}
              disabled={updateSettings.isPending}
              aria-invalid={Boolean(errors.serpKeywords)}
            />
            {errors.serpKeywords ? <p className="text-xs text-destructive">{errors.serpKeywords}</p> : null}
          </div>
          <div className="space-y-2">
            <Label htmlFor="competitor-min-sources">Минимум источников</Label>
            <Input
              id="competitor-min-sources"
              type="number"
              min={1}
              max={3}
              value={values.minSources}
              onChange={(event) => setField("minSources", event.target.value)}
              disabled={updateSettings.isPending}
              aria-invalid={Boolean(errors.minSources)}
            />
            {errors.minSources ? <p className="text-xs text-destructive">{errors.minSources}</p> : null}
          </div>
          <div className="space-y-2">
            <Label htmlFor="competitor-portal-pages">Портал: страниц в индексе</Label>
            <Input
              id="competitor-portal-pages"
              type="number"
              min={0}
              value={values.portalPages}
              onChange={(event) => setField("portalPages", event.target.value)}
              disabled={updateSettings.isPending}
              aria-invalid={Boolean(errors.portalPages)}
            />
            {errors.portalPages ? <p className="text-xs text-destructive">{errors.portalPages}</p> : null}
          </div>
          <div className="space-y-2">
            <Label htmlFor="competitor-portal-vis">Портал: визиты</Label>
            <Input
              id="competitor-portal-vis"
              type="number"
              min={0}
              value={values.portalVis}
              onChange={(event) => setField("portalVis", event.target.value)}
              disabled={updateSettings.isPending}
              aria-invalid={Boolean(errors.portalVis)}
            />
            {errors.portalVis ? <p className="text-xs text-destructive">{errors.portalVis}</p> : null}
          </div>
        </div>
      </div>
    </section>
  );
}
