import { ExternalLink, Globe2, KeyRound, Loader2, RefreshCw, Search, TrendingUp } from "lucide-react";
import { type FormEvent, useState } from "react";

import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Skeleton } from "@/components/ui/skeleton";
import { useSerpFeatures, useUrlKeywords } from "@/api/hooks/use-semrush";
import type { AnalysisQuickWin } from "@/api/types";
import { formatDateTime, formatNumber } from "@/lib/format";
import {
  hasAiOverview,
  hasPaa,
  intentLabel,
  semrushSourceLabel,
  serpFeatureLabel,
} from "@/lib/semrush";
import { cn } from "@/lib/utils";

import { KdBadge } from "./analysis-metrics";

function isPaaFeature(code: string): boolean {
  const normalized = code.trim().toLowerCase();
  return normalized === "paa" || normalized === "people_also_ask" || normalized === "people-also-ask";
}

function isAiFeature(code: string): boolean {
  const normalized = code.trim().toLowerCase();
  return normalized === "ai_overview" || normalized === "ai-overview";
}

export function SerpFeatureBadges({
  features,
  paaPresent,
  aiOverviewPresent,
  max = 4,
}: {
  features?: string[] | null;
  paaPresent?: boolean | null;
  aiOverviewPresent?: boolean | null;
  max?: number;
}) {
  const list = features ?? [];
  const paa = paaPresent ?? hasPaa(list);
  const ai = aiOverviewPresent ?? hasAiOverview(list);
  const others = list.filter((code) => !isPaaFeature(code) && !isAiFeature(code));
  const shown = others.slice(0, max);
  const rest = others.length - shown.length;

  if (!paa && !ai && shown.length === 0) return null;

  return (
    <div className="flex flex-wrap gap-1">
      {paa ? (
        <Badge variant="info" className="px-1.5 py-0 text-[9px] font-normal">
          PAA
        </Badge>
      ) : null}
      {ai ? (
        <Badge variant="violet" className="px-1.5 py-0 text-[9px] font-normal">
          AI Overview
        </Badge>
      ) : null}
      {shown.map((code) => (
        <Badge
          key={code}
          variant="outline"
          className="px-1.5 py-0 text-[9px] font-normal"
          title={serpFeatureLabel(code)}
        >
          {serpFeatureLabel(code)}
        </Badge>
      ))}
      {rest > 0 ? (
        <Badge
          variant="outline"
          className="px-1.5 py-0 text-[9px] font-normal"
          title={others.slice(max).map(serpFeatureLabel).join(", ")}
        >
          +{rest}
        </Badge>
      ) : null}
    </div>
  );
}

export function IntentBadges({ intents }: { intents?: string[] | null }) {
  if (!intents || intents.length === 0) {
    return <span className="text-subtle">—</span>;
  }
  return (
    <div className="flex flex-wrap gap-1">
      {intents.map((intent) => (
        <Badge key={intent} variant="outline" className="px-1.5 py-0 text-[9px] font-normal">
          {intentLabel(intent)}
        </Badge>
      ))}
    </div>
  );
}

export function TrendBars({ trends }: { trends?: number[] | null }) {
  if (!trends || trends.length === 0) {
    return <span className="text-subtle">—</span>;
  }
  const max = Math.max(...trends, 1);
  return (
    <div
      className="flex h-6 items-end gap-px"
      role="img"
      aria-label={`Динамика спроса: ${trends.join(", ")}`}
      title={trends.join(", ")}
    >
      {trends.map((value, index) => (
        <span
          key={`${index}-${value}`}
          className="w-1 rounded-sm bg-primary/70"
          style={{ height: `${Math.max(8, Math.round((value / max) * 100))}%` }}
        />
      ))}
    </div>
  );
}

export function AnalysisQuickWins({ items }: { items: AnalysisQuickWin[] }) {
  if (items.length === 0) {
    return (
      <EmptyState
        icon={TrendingUp}
        title="Быстрых побед нет"
        description="Нужны сохранённые изменения позиций SemRush: ключи на 8–20 месте с ростом или новые."
        compact
      />
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted-foreground">
        <span>Ключи на позициях 8–20 с ростом или новые, до 20 записей.</span>
        <span>Найдено: {items.length}</span>
      </div>
      <div className="overflow-x-auto rounded-xl border border-border bg-surface-2">
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead>Ключ</TableHead>
              <TableHead>Позиция</TableHead>
              <TableHead>Было</TableHead>
              <TableHead>Объём</TableHead>
              <TableHead>URL</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {items.map((item) => (
              <TableRow key={item.keyword}>
                <TableCell className="min-w-[180px] text-[13px] text-foreground">
                  {item.keyword}
                </TableCell>
                <TableCell className="tabular-nums text-foreground">
                  {item.position ?? "—"}
                </TableCell>
                <TableCell className="tabular-nums text-muted-foreground">
                  {item.position_previous ?? "—"}
                </TableCell>
                <TableCell className="tabular-nums text-muted-foreground">
                  {item.volume === null ? "—" : formatNumber(item.volume)}
                </TableCell>
                <TableCell className="min-w-[160px]">
                  {item.url ? (
                    <a
                      href={item.url}
                      target="_blank"
                      rel="noreferrer noopener"
                      className="inline-flex max-w-[240px] items-center gap-1 truncate font-mono text-[10px] text-primary hover:underline"
                      title={item.url}
                    >
                      <span className="truncate">{item.url}</span>
                      <ExternalLink className="size-3 shrink-0" aria-hidden />
                    </a>
                  ) : (
                    <span className="text-subtle">—</span>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}

function positionTone(position: number | null): string {
  if (position === null) return "text-subtle";
  if (position <= 3) return "text-success";
  if (position <= 10) return "text-primary";
  if (position <= 20) return "text-warning";
  return "text-muted-foreground";
}

export function UrlKeywordsPanel({ projectId }: { projectId: number | null }) {
  const [input, setInput] = useState("");
  const [submitted, setSubmitted] = useState("");
  const [inputError, setInputError] = useState<string | null>(null);
  const query = useUrlKeywords(projectId, submitted, { limit: 100 }, submitted.length > 0);

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    const value = input.trim();
    if (!value) {
      setInputError("Укажите URL страницы");
      return;
    }
    if (!/^https?:\/\/\S+$/.test(value)) {
      setInputError("Нужен абсолютный URL http(s)");
      return;
    }
    setInputError(null);
    setSubmitted(value);
  };

  return (
    <div className="space-y-3">
      <form onSubmit={handleSubmit} className="space-y-2 rounded-xl border border-border bg-surface-2 px-3 py-3">
        <Label htmlFor="semrush-url-keywords">URL страницы</Label>
        <div className="flex flex-col gap-2 sm:flex-row">
          <Input
            id="semrush-url-keywords"
            value={input}
            onChange={(event) => {
              setInput(event.target.value);
              if (inputError) setInputError(null);
            }}
            placeholder="https://example.ru/uslugi/okna"
            className="font-mono text-xs"
            aria-invalid={Boolean(inputError)}
            aria-describedby={inputError ? "semrush-url-keywords-error" : undefined}
          />
          <Button type="submit" className="shrink-0">
            <Search />
            Показать ключи
          </Button>
        </div>
        {inputError ? (
          <p id="semrush-url-keywords-error" className="text-xs text-destructive">
            {inputError}
          </p>
        ) : (
          <p className="text-[11px] text-muted-foreground">
            Введите адрес существующей страницы, чтобы увидеть её ключи, позиции, Kd и трафик.
          </p>
        )}
      </form>

      <div role="status" aria-live="polite" className="text-[11px] text-muted-foreground">
        {query.isLoading ? "Загружаем ключи URL…" : null}
      </div>

      {!submitted ? null : query.error ? (
        <ErrorState error={query.error} onRetry={() => void query.refetch()} compact />
      ) : query.isLoading ? (
        <div className="space-y-2">
          <Skeleton className="h-9 w-full" />
          <Skeleton className="h-9 w-full" />
          <Skeleton className="h-9 w-full" />
        </div>
      ) : query.data ? (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
              <Badge variant="outline" className="font-normal">
                {semrushSourceLabel(query.data.source)} от {formatDateTime(query.data.fetched_at)}
              </Badge>
              <span className="break-all font-mono text-[10px]">{query.data.url}</span>
            </div>
            <Button
              type="button"
              size="sm"
              variant="secondary"
              onClick={query.refresh}
              disabled={query.isRefreshing}
              aria-label="Обновить ключи URL"
            >
              {query.isRefreshing ? (
                <Loader2 className="size-3.5 animate-spin" />
              ) : (
                <RefreshCw className="size-3.5" />
              )}
              Обновить
            </Button>
          </div>
          {query.data.warnings.length > 0 ? (
            <ul className="space-y-1 text-[11px] text-warning">
              {query.data.warnings.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          ) : null}
          {query.data.items.length === 0 ? (
            <EmptyState
              icon={KeyRound}
              title="Ключей у URL нет"
              description="SemRush не нашёл ключей для этой страницы за выбранный месяц."
              compact
            />
          ) : (
            <div className="overflow-x-auto rounded-xl border border-border bg-surface-2">
              <Table>
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    <TableHead>Ключ</TableHead>
                    <TableHead>Позиция</TableHead>
                    <TableHead>Было</TableHead>
                    <TableHead>Объём</TableHead>
                    <TableHead>Kd</TableHead>
                    <TableHead>Интенты</TableHead>
                    <TableHead>Трафик</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {query.data.items.map((item) => (
                    <TableRow key={item.keyword}>
                      <TableCell className="min-w-[180px] text-[13px] text-foreground">
                        {item.keyword}
                      </TableCell>
                      <TableCell className={cn("tabular-nums", positionTone(item.position))}>
                        {item.position ?? "—"}
                      </TableCell>
                      <TableCell className="tabular-nums text-muted-foreground">
                        {item.position_previous ?? "—"}
                      </TableCell>
                      <TableCell className="tabular-nums text-foreground">
                        {item.volume === null ? "—" : formatNumber(item.volume)}
                      </TableCell>
                      <TableCell>
                        <KdBadge value={item.keyword_difficulty} />
                      </TableCell>
                      <TableCell>
                        <IntentBadges intents={item.intents} />
                      </TableCell>
                      <TableCell className="tabular-nums text-muted-foreground">
                        {item.traffic === null ? "—" : formatNumber(item.traffic)}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </div>
      ) : null}
    </div>
  );
}

export function SerpFeaturesPanel({
  projectId,
  defaultKeyword,
}: {
  projectId: number | null;
  defaultKeyword?: string | null;
}) {
  const [keyword, setKeyword] = useState(defaultKeyword ?? "");
  const [requested, setRequested] = useState(false);
  const query = useSerpFeatures(projectId, keyword.trim() || null, {
    limit: 10,
    enabled: requested && projectId !== null,
  });

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    setRequested(true);
  };

  return (
    <section className="rounded-xl border border-border bg-surface-2 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="flex items-center gap-1.5 text-sm font-medium text-foreground">
          <Globe2 className="size-4 text-subtle" />
          Выдача SemRush по запросу
        </p>
        <Badge variant="outline" className="font-normal">
          до 10 результатов
        </Badge>
      </div>
      <form onSubmit={handleSubmit} className="mt-3 flex flex-col gap-2 sm:flex-row">
        <Label htmlFor="semrush-serp-keyword" className="sr-only">
          Запрос для выдачи SemRush
        </Label>
        <Input
          id="semrush-serp-keyword"
          value={keyword}
          onChange={(event) => setKeyword(event.target.value)}
          placeholder={defaultKeyword ?? "Главный запрос проекта"}
        />
        <Button type="submit" variant="secondary" className="shrink-0">
          <Search />
          Показать выдачу
        </Button>
      </form>
      <div role="status" aria-live="polite" className="mt-2 text-[11px] text-muted-foreground">
        {query.isLoading ? "Загружаем выдачу SemRush…" : null}
      </div>
      {!requested ? null : query.error ? (
        <div className="mt-3">
          <ErrorState error={query.error} onRetry={() => void query.refetch()} compact />
        </div>
      ) : query.isLoading ? (
        <div className="mt-3 space-y-2">
          <Skeleton className="h-8 w-full" />
          <Skeleton className="h-8 w-full" />
        </div>
      ) : query.data ? (
        <div className="mt-3 space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <SerpFeatureBadges
              features={query.data.results.flatMap((item) => item.keyword_serp_features)}
              paaPresent={query.data.paa_present}
              aiOverviewPresent={query.data.ai_overview_present}
            />
            <span className="text-[11px] text-muted-foreground">
              {semrushSourceLabel(query.data.source)} от {formatDateTime(query.data.fetched_at)}
            </span>
            <Button
              type="button"
              size="sm"
              variant="ghost"
              onClick={query.refresh}
              disabled={query.isRefreshing}
              aria-label="Обновить выдачу SemRush"
            >
              {query.isRefreshing ? (
                <Loader2 className="size-3.5 animate-spin" />
              ) : (
                <RefreshCw className="size-3.5" />
              )}
              Обновить
            </Button>
          </div>
          {query.data.results.length === 0 ? (
            <EmptyState
              icon={Globe2}
              title="Выдача пуста"
              description="SemRush не вернул результатов для этого запроса."
              compact
            />
          ) : (
            <ul className="space-y-1.5">
              {query.data.results.map((item) => (
                <li
                  key={`${item.position}-${item.domain}-${item.url ?? ""}`}
                  className="rounded-lg border border-border bg-control px-3 py-2"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="flex items-center gap-2 text-xs text-foreground">
                      <span className="tabular-nums text-subtle">#{item.position}</span>
                      {item.domain}
                    </span>
                    {item.traffic !== null ? (
                      <span className="text-[11px] tabular-nums text-muted-foreground">
                        трафик {formatNumber(item.traffic)}
                      </span>
                    ) : null}
                  </div>
                  {item.url ? (
                    <a
                      href={item.url}
                      target="_blank"
                      rel="noreferrer noopener"
                      className="mt-0.5 block truncate font-mono text-[10px] text-primary hover:underline"
                      title={item.url}
                    >
                      {item.url}
                    </a>
                  ) : null}
                  {item.keyword_serp_features.length > 0 ? (
                    <div className="mt-1.5">
                      <SerpFeatureBadges features={item.keyword_serp_features} max={3} />
                    </div>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
        </div>
      ) : null}
    </section>
  );
}
