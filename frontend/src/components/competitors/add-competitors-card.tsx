import { AlertTriangle, CheckCircle2, Loader2, Plus, Sparkles } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { useAddCompetitors } from "@/api/hooks/use-competitors";
import type { CompetitorsAddResult } from "@/api/types";
import { COMPETITOR_LIMITS } from "@/lib/constants";
import { getErrorMessage } from "@/lib/errors";
import { parseUrlList } from "@/lib/parse";

interface AddCompetitorsCardProps {
  projectId: number;
  currentCount: number;
}

export function AddCompetitorsCard({ projectId, currentCount }: AddCompetitorsCardProps) {
  const [value, setValue] = useState("");
  const [result, setResult] = useState<CompetitorsAddResult | null>(null);
  const addCompetitors = useAddCompetitors(projectId);
  const urls = parseUrlList(value);
  const wouldExceed = currentCount + urls.length > COMPETITOR_LIMITS.max;

  const handleSubmit = async () => {
    if (urls.length === 0) return;
    try {
      const response = await addCompetitors.mutateAsync({ urls });
      setResult(response);
      setValue("");
      const parts = [`добавлено ${response.added.length}`];
      if (response.invalid.length > 0) parts.push(`ошибок ${response.invalid.length}`);
      if (response.duplicates.length > 0) parts.push(`дублей ${response.duplicates.length}`);
      toast.success("Ссылки обработаны", { description: parts.join(" · ") });
    } catch (error) {
      toast.error(getErrorMessage(error));
    }
  };

  return (
    <section className="glass-panel p-5">
      <div className="flex items-start gap-3">
        <div className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-white/[0.08] bg-white/[0.03]">
          <Plus className="size-4 text-primary" />
        </div>
        <div>
          <h3 className="font-display text-sm font-semibold text-foreground">
            Добавить конкурентов
          </h3>
          <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
            По одной ссылке на строку. Некорректные URL и дубли не помешают
            добавить остальные.
          </p>
        </div>
      </div>

      <Textarea
        value={value}
        onChange={(event) => {
          setValue(event.target.value);
          if (result) setResult(null);
        }}
        placeholder={"https://competitor.ru\ncompetitor2.ru\nhttps://competitor3.ru/page"}
        className="mt-4 min-h-[168px] font-mono text-xs leading-relaxed"
        aria-label="Список URL конкурентов"
      />

      <div className="mt-2 flex items-center justify-between gap-2 text-[11px] text-muted-foreground">
        <span>
          {urls.length > 0
            ? `${urls.length} ${urls.length === 1 ? "ссылка" : "ссылок"} к добавлению`
            : "Поддерживаются домены и полные URL"}
        </span>
        <span className="tabular-nums">
          {currentCount} / {COMPETITOR_LIMITS.max}
        </span>
      </div>

      {wouldExceed ? (
        <p className="mt-3 flex items-start gap-1.5 rounded-lg border border-warning/25 bg-warning/[0.06] px-2.5 py-2 text-[11px] text-warning">
          <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
          Больше {COMPETITOR_LIMITS.max} конкурентов проект не примет.
        </p>
      ) : null}

      <Button
        className="mt-4 w-full"
        onClick={() => void handleSubmit()}
        disabled={addCompetitors.isPending || urls.length === 0 || wouldExceed}
      >
        {addCompetitors.isPending ? (
          <Loader2 className="size-4 animate-spin" />
        ) : (
          <Plus className="size-4" />
        )}
        Добавить в проект
      </Button>

      {result ? (
        <div className="mt-4 space-y-2 rounded-lg border border-white/[0.07] bg-black/20 p-3">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
            <span className="inline-flex items-center gap-1.5 text-success">
              <CheckCircle2 className="size-3.5" />
              Добавлено: {result.added.length}
            </span>
            {result.invalid.length > 0 ? (
              <span className="text-destructive">Ошибок: {result.invalid.length}</span>
            ) : null}
            {result.duplicates.length > 0 ? (
              <span className="text-warning">Дублей: {result.duplicates.length}</span>
            ) : null}
            <span className="ml-auto text-muted-foreground">Всего: {result.total}</span>
          </div>
          {result.invalid.length > 0 ? (
            <ul className="max-h-28 space-y-1 overflow-y-auto text-[11px] text-muted-foreground">
              {result.invalid.map((item) => (
                <li key={item.url} className="truncate">
                  <span className="text-destructive">{item.url}</span>
                  {item.error ? ` — ${item.error}` : ""}
                </li>
              ))}
            </ul>
          ) : null}
          {result.duplicates.length > 0 ? (
            <p className="truncate text-[11px] text-muted-foreground">
              Дубли: {result.duplicates.join(", ")}
            </p>
          ) : null}
        </div>
      ) : null}

      <p className="mt-3 flex items-start gap-1.5 text-[11px] leading-relaxed text-muted-foreground/60">
        <Sparkles className="mt-0.5 size-3 shrink-0" />
        Рекомендуется {COMPETITOR_LIMITS.min}–{COMPETITOR_LIMITS.max} доменов. Больше{" "}
        {COMPETITOR_LIMITS.max} проект не примет.
      </p>
    </section>
  );
}
