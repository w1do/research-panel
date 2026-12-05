import { Archive, ArrowRight, CheckCircle2, Cpu, FileText, Flame, Lightbulb, ListChecks, Loader2, RefreshCw, Sparkles, Target } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { ConfigRequiredNotice } from "@/components/common/config-required-notice";
import { LlmErrorNotice } from "@/components/common/llm-error-notice";
import { CopyButton } from "@/components/common/copy-button";
import { EmptyState } from "@/components/common/empty-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useRegenerateRecommendation, useRun } from "@/api/hooks/use-research";
import type {
  AnalysisPageType,
  AnalysisPriority,
  Recommendation,
  RecommendationOpportunityAction,
} from "@/api/types";
import {
  getConfigurationErrorCode,
  getErrorMessage,
  isApiErrorCode,
  type ConfigurationErrorCode,
} from "@/lib/errors";
import { formatDateTime, formatModelName } from "@/lib/format";
import { KdBadge } from "./analysis-metrics";
import { PAGE_TYPE_LABELS, PRIORITY_LABELS } from "./analysis-labels";

interface RecommendationTabProps {
  runId: number;
  recommendation: Recommendation | null;
  recommendationsCount: number;
  projectId: number | null;
  onCreateBrief?: (request: {
    clusterId?: string;
    pageType?: AnalysisPageType;
    keyword?: string;
  }) => void;
  onOpenCluster?: (clusterId: string) => void;
}

const OPPORTUNITY_ACTION_LABELS: Record<RecommendationOpportunityAction, string> = {
  new_page: "Новая страница",
  extend_page: "Дополнить страницу",
  faq_block: "FAQ-блок",
  skip: "Пропустить",
};

const OPPORTUNITY_ACTION_VARIANTS: Record<
  RecommendationOpportunityAction,
  "success" | "info" | "warning" | "secondary"
> = {
  new_page: "success",
  extend_page: "info",
  faq_block: "warning",
  skip: "secondary",
};

function recommendationSignature(recommendation: Recommendation | null): string | null {
  return recommendation ? `${recommendation.id}:${recommendation.created_at}` : null;
}

export function RecommendationTab({
  runId,
  recommendation,
  recommendationsCount,
  projectId,
  onCreateBrief,
  onOpenCluster,
}: RecommendationTabProps) {
  const [awaiting, setAwaiting] = useState(false);
  const [configError, setConfigError] = useState<ConfigurationErrorCode | null>(null);
  const [snapshotMissing, setSnapshotMissing] = useState(false);
  const baselineRef = useRef<string | null>(null);
  const regenerate = useRegenerateRecommendation(runId);
  const liveQuery = useRun(runId, { pollIntervalMs: awaiting ? 2500 : false });
  const liveRecommendation = liveQuery.data?.recommendation ?? recommendation;

  useEffect(() => {
    if (!awaiting) return;
    const next = liveQuery.data?.recommendation;
    if (next && recommendationSignature(next) !== baselineRef.current) {
      setAwaiting(false);
      toast.success("Рекомендация обновлена");
    }
  }, [awaiting, liveQuery.data]);

  useEffect(() => {
    if (!awaiting) return;
    const timeout = window.setTimeout(() => {
      setAwaiting(false);
      toast.message("Генерация занимает больше времени", {
        description: "Рекомендация появится в прогоне после завершения.",
      });
    }, 120_000);
    return () => window.clearTimeout(timeout);
  }, [awaiting]);

  const handleRegenerate = async () => {
    setConfigError(null);
    setSnapshotMissing(false);
    baselineRef.current = recommendationSignature(recommendation);
    setAwaiting(true);
    try {
      await regenerate.mutateAsync();
      toast.info("Генерация рекомендации запущена");
    } catch (error) {
      setAwaiting(false);
      const code = getConfigurationErrorCode(error);
      if (code) {
        setConfigError(code);
        return;
      }
      if (isApiErrorCode(error, "snapshot_not_found")) {
        setSnapshotMissing(true);
        return;
      }
      if (isApiErrorCode(error, "run_in_progress")) return;
      toast.error(getErrorMessage(error));
    }
  };

  const actionButton = (
    <Button
      type="button"
      variant="secondary"
      size="sm"
      onClick={() => void handleRegenerate()}
      disabled={awaiting || regenerate.isPending}
    >
      {awaiting || regenerate.isPending ? (
        <Loader2 className="size-4 animate-spin" />
      ) : (
        <RefreshCw />
      )}
      Перегенерировать
    </Button>
  );

  if (snapshotMissing) {
    return (
      <EmptyState
        icon={Archive}
        title="Снимок недоступен"
        description="Снимок недоступен: удалён политикой хранения или прогон не завершён."
      />
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
          {recommendationsCount > 0 ? (
            <Badge variant="outline" className="font-normal">
              Версия {recommendationsCount}
            </Badge>
          ) : null}
          {liveRecommendation ? (
            <>
              <Badge
                variant={liveRecommendation.status === "success" ? "success" : "danger"}
                className="gap-1 font-normal"
              >
                {liveRecommendation.status === "success" ? <CheckCircle2 className="size-3" /> : null}
                {liveRecommendation.status === "success" ? "Готово" : "Ошибка генерации"}
              </Badge>
              <Badge variant="outline" className="gap-1 font-normal">
                <Cpu className="size-3" />
                {formatModelName(liveRecommendation.model)}
              </Badge>
              <span>{formatDateTime(liveRecommendation.created_at)}</span>
            </>
          ) : null}
        </div>
        {actionButton}
      </div>

      {configError ? (
        <ConfigRequiredNotice code={configError} projectId={projectId} />
      ) : null}

      {awaiting ? (
        <div className="flex items-center gap-3 rounded-xl border border-primary/20 bg-primary/[0.04] px-4 py-3">
          <Loader2 className="size-4 animate-spin text-primary" />
          <div>
            <p className="text-sm font-medium text-foreground">Генерируем рекомендацию</p>
            <p className="mt-0.5 text-xs text-muted-foreground">
              Модель анализирует снимок конкурентов. Результат появится автоматически.
            </p>
          </div>
        </div>
      ) : null}

      {!liveRecommendation && !awaiting ? (
        <EmptyState
          icon={Sparkles}
          title="Рекомендация ещё не сформирована"
          description="Запустите генерацию — LLM предложит тайтл, дескрипшен и план контента под главный запрос."
        />
      ) : null}

      {liveRecommendation?.status === "error" && !awaiting ? (
        <div className="space-y-2">
          <LlmErrorNotice
            code={liveRecommendation.error_code}
            message={liveRecommendation.error}
            projectId={projectId}
            onRetry={() => void handleRegenerate()}
            isRetrying={awaiting || regenerate.isPending}
          />
          <p className="px-1 text-[11px] text-muted-foreground/70">
            Аналитика конкурентов и ключей сохранена — она доступна на остальных вкладках.
          </p>
        </div>
      ) : null}

      {liveRecommendation?.status === "success" ? (
        <>
          {liveRecommendation.h1 ? (
            <section className="rounded-xl border border-primary/20 bg-primary/[0.04] p-4">
              <p className="eyebrow text-primary">H1</p>
              <p className="mt-1.5 font-display text-lg font-semibold leading-snug text-foreground">
                {liveRecommendation.h1}
              </p>
            </section>
          ) : null}

          {liveRecommendation.summary ? (
            <p className="rounded-xl border border-white/[0.06] bg-white/[0.02] px-4 py-3 text-sm leading-relaxed text-muted-foreground">
              {liveRecommendation.summary}
            </p>
          ) : null}

          <div className="grid gap-3 lg:grid-cols-2">
            <section className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-4">
              <div className="flex items-center justify-between gap-2">
                <p className="eyebrow">Title</p>
                {liveRecommendation.title ? (
                  <CopyButton value={liveRecommendation.title} label="Скопировать title" />
                ) : null}
              </div>
              <p className="mt-2 text-sm font-medium leading-snug text-foreground">
                {liveRecommendation.title || "—"}
              </p>
              {liveRecommendation.title ? (
                <p className="mt-2 text-[11px] tabular-nums text-muted-foreground">
                  {liveRecommendation.title.length} символов
                </p>
              ) : null}
            </section>

            <section className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-4">
              <div className="flex items-center justify-between gap-2">
                <p className="eyebrow">Description</p>
                {liveRecommendation.description ? (
                  <CopyButton
                    value={liveRecommendation.description}
                    label="Скопировать description"
                  />
                ) : null}
              </div>
              <p className="mt-2 text-sm leading-relaxed text-foreground/90">
                {liveRecommendation.description || "—"}
              </p>
              {liveRecommendation.description ? (
                <p className="mt-2 text-[11px] tabular-nums text-muted-foreground">
                  {liveRecommendation.description.length} символов
                </p>
              ) : null}
            </section>
          </div>

          {liveRecommendation.keyword_strategy ? (
            <section className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-4">
              <div className="flex items-center gap-2">
                <Target className="size-4 text-primary" />
                <p className="text-sm font-medium text-foreground">Стратегия ключей</p>
              </div>
              <div className="mt-3 rounded-lg border border-primary/20 bg-primary/[0.04] px-3 py-2.5">
                <p className="text-[10px] uppercase tracking-[0.14em] text-primary">Основной ключ</p>
                <p className="mt-1 text-sm font-medium text-foreground">
                  {liveRecommendation.keyword_strategy.primary}
                </p>
              </div>
              {liveRecommendation.keyword_strategy.secondary.length > 0 ? (
                <div className="mt-3">
                  <p className="text-[10px] uppercase tracking-[0.14em] text-muted-foreground/60">
                    Второстепенные
                  </p>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {liveRecommendation.keyword_strategy.secondary.map((keyword) => (
                      <span
                        key={keyword}
                        className="rounded-full border border-white/[0.07] bg-black/20 px-2.5 py-1 text-[11px] text-muted-foreground"
                      >
                        {keyword}
                      </span>
                    ))}
                  </div>
                </div>
              ) : null}
              {liveRecommendation.keyword_strategy.long_tail.length > 0 ? (
                <div className="mt-3">
                  <p className="text-[10px] uppercase tracking-[0.14em] text-muted-foreground/60">
                    Длинный хвост
                  </p>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {liveRecommendation.keyword_strategy.long_tail.map((keyword) => (
                      <span
                        key={keyword}
                        className="rounded-full border border-white/[0.07] bg-black/20 px-2.5 py-1 text-[11px] text-muted-foreground"
                      >
                        {keyword}
                      </span>
                    ))}
                  </div>
                </div>
              ) : null}
              {liveRecommendation.keyword_strategy.excluded.length > 0 ? (
                <div className="mt-3">
                  <p className="text-[10px] uppercase tracking-[0.14em] text-muted-foreground/60">
                    Не брать
                  </p>
                  <div className="mt-1.5 space-y-1.5">
                    {liveRecommendation.keyword_strategy.excluded.map((item) => (
                      <div key={item.keyword} className="flex flex-wrap items-baseline gap-2 text-[11px]">
                        <span className="text-foreground/80">{item.keyword}</span>
                        <span className="text-muted-foreground">— {item.reason}</span>
                      </div>
                    ))}
                  </div>
                </div>
              ) : null}
            </section>
          ) : null}

          {(liveRecommendation.cluster_plan?.length ?? 0) > 0 ? (
            <section className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-4">
              <div className="flex items-center gap-2">
                <ListChecks className="size-4 text-primary" />
                <p className="text-sm font-medium text-foreground">План по кластерам</p>
              </div>
              <div className="mt-3 grid gap-2 lg:grid-cols-2">
                {liveRecommendation.cluster_plan?.map((item) => (
                  <article
                    key={item.cluster_id}
                    className="rounded-lg border border-white/[0.06] bg-black/20 p-3"
                  >
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge variant="outline" className="font-normal">
                        {PAGE_TYPE_LABELS[item.page_type as AnalysisPageType] ?? item.page_type}
                      </Badge>
                      <Badge
                        variant={item.priority === "high" ? "danger" : item.priority === "medium" ? "warning" : "secondary"}
                        className="font-normal"
                      >
                        {PRIORITY_LABELS[item.priority as AnalysisPriority] ?? item.priority}
                      </Badge>
                      <span className="text-[10px] text-muted-foreground/60">{item.cluster_id}</span>
                    </div>
                    <p className="mt-2 font-mono text-[11px] text-foreground/80">
                      {item.target_url_hint}
                    </p>
                    <p className="mt-1 text-[11px] leading-relaxed text-muted-foreground">
                      {item.rationale}
                    </p>
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      className="mt-2 h-7 px-2 text-[11px]"
                      onClick={() =>
                        onCreateBrief?.({
                          clusterId: item.cluster_id,
                          pageType: item.page_type as AnalysisPageType,
                        })
                      }
                      disabled={!onCreateBrief}
                      title={onCreateBrief ? "Создать бриф по кластеру" : "Брифы появятся после подключения"}
                    >
                      <ArrowRight />
                      Бриф по кластеру
                    </Button>
                  </article>
                ))}
              </div>
            </section>
          ) : null}

          {(liveRecommendation.opportunity_plan?.length ?? 0) > 0 ? (
            <section className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-4">
              <div className="flex items-center gap-2">
                <Target className="size-4 text-accent" />
                <p className="text-sm font-medium text-foreground">План по свободному спросу</p>
              </div>
              <div className="mt-3 grid gap-2 lg:grid-cols-2">
                {liveRecommendation.opportunity_plan?.map((item) => (
                  <article
                    key={`${item.keyword}-${item.action}`}
                    className="rounded-lg border border-white/[0.06] bg-black/20 p-3"
                  >
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge
                        variant={OPPORTUNITY_ACTION_VARIANTS[item.action]}
                        className="font-normal"
                      >
                        {OPPORTUNITY_ACTION_LABELS[item.action]}
                      </Badge>
                      {item.volume !== null ? (
                        <span className="text-[10px] tabular-nums text-muted-foreground">
                          {item.volume.toLocaleString("ru-RU")} / мес
                        </span>
                      ) : null}
                      {item.difficulty !== null ? (
                        <span className="text-[10px] text-muted-foreground">
                          Kd <KdBadge value={item.difficulty} />
                        </span>
                      ) : null}
                    </div>
                    <p className="mt-1.5 text-xs font-medium text-foreground">{item.keyword}</p>
                    <p className="mt-1 text-[11px] leading-relaxed text-muted-foreground">
                      {item.rationale}
                    </p>
                    <div className="mt-2 flex flex-wrap items-center gap-2">
                      {item.target_cluster_id && onOpenCluster ? (
                        <button
                          type="button"
                          onClick={() => onOpenCluster(item.target_cluster_id ?? "")}
                          className="text-[11px] text-primary underline-offset-4 hover:underline"
                        >
                          Кластер {item.target_cluster_id}
                        </button>
                      ) : item.target_cluster_id ? (
                        <span className="text-[11px] text-muted-foreground">
                          Кластер {item.target_cluster_id}
                        </span>
                      ) : null}
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        className="h-7 px-2 text-[11px]"
                        onClick={() =>
                          onCreateBrief?.({
                            keyword: item.keyword,
                            clusterId: item.target_cluster_id ?? undefined,
                          })
                        }
                        disabled={!onCreateBrief || item.action === "skip"}
                        title={
                          item.action === "skip"
                            ? "Для пропущенных ключей бриф не нужен"
                            : "Создать бриф по ключу"
                        }
                      >
                        <FileText className="size-3" />
                        Бриф
                      </Button>
                    </div>
                  </article>
                ))}
              </div>
            </section>
          ) : null}

          {liveRecommendation.content_plan ? (
            <section className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-4">
              <div className="flex items-center gap-2">
                <ListChecks className="size-4 text-primary" />
                <p className="text-sm font-medium text-foreground">План контента</p>
              </div>
              <div className="mt-4 space-y-4">
                <div className="rounded-lg border border-primary/20 bg-primary/[0.04] px-3 py-2.5">
                  <p className="text-[10px] uppercase tracking-[0.14em] text-primary">H1</p>
                  <p className="mt-1 text-sm font-medium text-foreground">
                    {liveRecommendation.content_plan.h1}
                  </p>
                </div>
                {liveRecommendation.content_plan.sections.length > 0 ? (
                  <ol className="space-y-3">
                    {liveRecommendation.content_plan.sections.map((section, index) => (
                      <li
                        key={`${section.h2}-${index}`}
                        className="rounded-lg border border-white/[0.06] bg-black/20 p-3"
                      >
                        <p className="flex items-start gap-2 text-[13px] font-medium text-foreground">
                          <span className="mt-0.5 inline-flex size-4 shrink-0 items-center justify-center rounded bg-white/[0.06] text-[10px] tabular-nums text-muted-foreground">
                            {index + 1}
                          </span>
                          {section.h2}
                        </p>
                        {section.points.length > 0 ? (
                          <ul className="mt-2 space-y-1 pl-6 text-xs leading-relaxed text-muted-foreground">
                            {section.points.map((point) => (
                              <li
                                key={point}
                                className="relative before:absolute before:-left-3 before:top-[0.55em] before:size-1 before:rounded-full before:bg-primary/50"
                              >
                                {point}
                              </li>
                            ))}
                          </ul>
                        ) : null}
                      </li>
                    ))}
                  </ol>
                ) : null}
                {liveRecommendation.content_plan.lsi.length > 0 ? (
                  <div>
                    <p className="flex items-center gap-1.5 text-[10px] uppercase tracking-[0.14em] text-muted-foreground">
                      <Lightbulb className="size-3" />
                      LSI-запросы
                    </p>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {liveRecommendation.content_plan.lsi.map((term) => (
                        <span
                          key={term}
                          className="rounded-full border border-white/[0.08] bg-white/[0.03] px-2.5 py-1 text-[11px] text-foreground/80"
                        >
                          {term}
                        </span>
                      ))}
                    </div>
                  </div>
                ) : null}
                {liveRecommendation.content_plan.notes ? (
                  <p className="rounded-lg border border-white/[0.06] bg-black/20 px-3 py-2 text-xs leading-relaxed text-muted-foreground">
                    {liveRecommendation.content_plan.notes}
                  </p>
                ) : null}
              </div>
            </section>
          ) : null}

          {liveRecommendation.competitor_insights.length > 0 ? (
            <section className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-4">
              <div className="flex items-center gap-2">
                <Sparkles className="size-4 text-accent" />
                <p className="text-sm font-medium text-foreground">Инсайты по конкурентам</p>
              </div>
              <div className="mt-3 grid gap-2 lg:grid-cols-2">
                {liveRecommendation.competitor_insights.map((insight) => (
                  <article
                    key={insight.domain}
                    className="rounded-lg border border-white/[0.06] bg-black/20 p-3"
                  >
                    <p className="text-xs font-medium text-foreground">{insight.domain}</p>
                    <dl className="mt-2 space-y-1.5 text-[11px] leading-relaxed">
                      <div>
                        <dt className="text-success/90">Сильные стороны</dt>
                        <dd className="text-muted-foreground">{insight.strengths}</dd>
                      </div>
                      <div>
                        <dt className="text-destructive/90">Слабые стороны</dt>
                        <dd className="text-muted-foreground">{insight.weaknesses}</dd>
                      </div>
                      {insight.take ? (
                        <div>
                          <dt className="text-success/90">Взять</dt>
                          <dd className="text-muted-foreground">{insight.take}</dd>
                        </div>
                      ) : null}
                      {insight.avoid ? (
                        <div>
                          <dt className="text-warning/90">Избегать</dt>
                          <dd className="text-muted-foreground">{insight.avoid}</dd>
                        </div>
                      ) : null}
                      {insight.title_suggestion ? (
                        <div>
                          <dt className="text-muted-foreground/60">Title</dt>
                          <dd className="text-foreground/80">{insight.title_suggestion}</dd>
                        </div>
                      ) : null}
                      {insight.description_suggestion ? (
                        <div>
                          <dt className="text-muted-foreground/60">Description</dt>
                          <dd className="text-foreground/80">{insight.description_suggestion}</dd>
                        </div>
                      ) : null}
                    </dl>
                  </article>
                ))}
              </div>
            </section>
          ) : null}

          {(liveRecommendation.quick_wins?.length ?? 0) > 0 ? (
            <section className="rounded-xl border border-success/20 bg-success/[0.04] p-4">
              <div className="flex items-center gap-2">
                <Flame className="size-4 text-success" />
                <p className="text-sm font-medium text-foreground">Быстрые улучшения</p>
              </div>
              <ul className="mt-2.5 space-y-1.5">
                {liveRecommendation.quick_wins?.map((item) => (
                  <li key={item} className="flex items-start gap-2 text-xs leading-relaxed text-muted-foreground">
                    <span className="mt-1.5 size-1 shrink-0 rounded-full bg-success/70" />
                    {item}
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
