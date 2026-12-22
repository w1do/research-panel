import {
  AlertTriangle,
  ArrowRight,
  BarChart3,
  FilterX,
  Flame,
  KeyRound,
  Layers,
  Lightbulb,
  Loader2,
  ShieldAlert,
  Sparkles,
  Users,
} from "lucide-react";
import { useEffect, useState, type ComponentType } from "react";

import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useRunAnalysis } from "@/api/hooks/use-research";
import type { AnalysisCluster, RunAnalysis } from "@/api/types";
import { cn } from "@/lib/utils";

import { AnalysisClusters } from "./analysis-clusters";
import { AnalysisDataSources } from "./analysis-data-sources";
import { AnalysisOpportunities } from "./analysis-opportunities";
import { AnalysisPipeline } from "./analysis-pipeline";
import { AnalysisCoverage } from "./analysis-coverage";
import { AnalysisExcluded } from "./analysis-excluded";
import { AnalysisGaps } from "./analysis-gaps";
import { AnalysisKeywords } from "./analysis-keywords";
import { AnalysisSerp } from "./analysis-serp";
import { AnalysisQuickWins, UrlKeywordsPanel } from "./semrush-insights";

type AnalysisSection =
  | "gaps"
  | "opportunities"
  | "keywords"
  | "clusters"
  | "coverage"
  | "serp"
  | "quick-wins"
  | "url-keywords"
  | "excluded";

const SECTION_TRIGGER_CLASS =
  "gap-1.5";

function KpiCard({
  label,
  value,
  icon: Icon,
  tone,
}: {
  label: string;
  value: number;
  icon: ComponentType<{ className?: string }>;
  tone: string;
}) {
  return (
    <div className="rounded-xl border border-border bg-surface-2 px-3.5 py-3">
      <div className="flex items-center gap-1.5 text-[10px] text-subtle">
        <Icon className={cn("size-3.5", tone)} />
        {label}
      </div>
      <p className="mt-1.5 text-[20px] font-medium leading-none tracking-[-0.02em] tabular-nums text-foreground">
        {value}
      </p>
    </div>
  );
}

function SectionCount({ value }: { value: number }) {
  return (
    <span className="rounded bg-surface-3 px-1.5 py-0.5 text-[10px] tabular-nums text-muted-foreground">
      {value}
    </span>
  );
}

function AnalysisPending({ active }: { active: boolean }) {
  return (
    <div className="flex items-start gap-3 rounded-xl border border-border bg-surface-2 px-4 py-4">
      {active ? (
        <Loader2 className="mt-0.5 size-4 shrink-0 animate-spin text-primary" />
      ) : (
        <BarChart3 className="mt-0.5 size-4 shrink-0 text-subtle" />
      )}
      <div>
        <p className="text-sm font-medium text-foreground">
          {active ? "Анализ готовится вместе с прогоном" : "Анализ пока недоступен"}
        </p>
        <p className="mt-1 max-w-2xl text-xs leading-relaxed text-muted-foreground">
          {active
            ? "Ключи, разрывы, кластеры и матрица покрытия появятся здесь сразу после завершения сбора данных."
            : "Для этого прогона нет снимка выдачи — анализ появится после успешного сбора данных."}
        </p>
      </div>
    </div>
  );
}

function AnalysisHowTo({ onSection }: { onSection: (section: AnalysisSection) => void }) {
  const steps: { title: string; detail: string; section: AnalysisSection; disabled?: boolean }[] = [
    {
      title: "Возьмите кластер с высоким приоритетом",
      detail: "Начните с самого объёмного и релевантного кластера.",
      section: "clusters",
    },
    {
      title: "Определите тип страницы",
      detail: "Лендинг, услуга, категория, статья или FAQ — по типу кластера.",
      section: "clusters",
    },
    {
      title: "Закройте gaps",
      detail: "Добавьте ключи, где конкуренты обгоняют ваш сайт.",
      section: "gaps",
    },
    {
      title: "Учтите SERP-паттерны",
      detail: "Длины мета, доли интентов, вопросы и похожие запросы.",
      section: "serp",
    },
    {
      title: "Сгенерируйте бриф",
      detail: "Следующий этап: бриф по кластеру с готовой структурой.",
      section: "clusters",
      disabled: true,
    },
  ];

  return (
    <section className="rounded-xl border border-border bg-surface-2 p-4">
      <div className="flex items-center gap-2">
        <Sparkles className="size-4 text-subtle" />
        <h4 className="text-sm font-medium text-foreground">Как строить контент</h4>
      </div>
      <div className="mt-3 space-y-1">
        {steps.map((step, index) => (
          <button
            key={step.title}
            type="button"
            onClick={() => onSection(step.section)}
            className={cn(
              "flex w-full items-start gap-2.5 rounded-lg px-2 py-1.5 text-left transition-colors",
              step.disabled
                ? "cursor-default opacity-70"
                : "hover:bg-surface-3",
            )}
            title={step.disabled ? "Бриф появится на следующем этапе" : undefined}
          >
            <span className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full border border-border bg-control text-[10px] font-semibold tabular-nums text-muted-foreground">
              {index + 1}
            </span>
            <span className="min-w-0">
              <span className="flex items-center gap-1.5 text-xs font-medium text-foreground">
                {step.title}
                {step.disabled ? (
                  <Badge variant="outline" className="px-1.5 py-0 text-[9px] font-normal">
                    скоро
                  </Badge>
                ) : (
                  <ArrowRight className="size-3 text-subtle" />
                )}
              </span>
              <span className="mt-0.5 block text-[11px] leading-relaxed text-muted-foreground">
                {step.detail}
              </span>
            </span>
          </button>
        ))}
      </div>
    </section>
  );
}

function AnalysisOverview({ analysis }: { analysis: RunAnalysis }) {
  const { summary } = analysis;
  const excludedCount =
    summary.excluded_count ??
    (summary.excluded_by_reason
      ? Object.values(summary.excluded_by_reason).reduce((sum, count) => sum + count, 0)
      : analysis.excluded_keywords?.length ?? 0);
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-7">
        <KpiCard label="Ключей" value={summary.total_keywords} icon={KeyRound} tone="text-primary" />
        <KpiCard label="Высокий" value={summary.high_priority_count} icon={Flame} tone="text-destructive" />
        <KpiCard label="Разрывов" value={summary.gaps_count} icon={ShieldAlert} tone="text-warning" />
        <KpiCard label="Кластеров" value={summary.clusters_count} icon={Layers} tone="text-accent" />
        <KpiCard label="Конкурентов" value={summary.competitors_count} icon={Users} tone="text-muted-foreground" />
        <KpiCard label="Свободный" value={analysis.summary.untapped_count ?? analysis.opportunities?.length ?? 0} icon={Sparkles} tone="text-accent" />
        <KpiCard label="Отсеяно" value={excludedCount} icon={FilterX} tone="text-subtle" />
      </div>

      {summary.insights.length > 0 ? (
        <div className="rounded-xl border border-border bg-surface-2 px-3.5 py-3">
          <div className="flex items-center gap-1.5 text-[10px] text-subtle">
            <Lightbulb className="size-3" />
            Выводы
          </div>
          <ul className="mt-2 space-y-1.5">
            {summary.insights.map((insight) => (
              <li
                key={insight}
                className="flex items-start gap-2 text-[11px] leading-relaxed text-muted-foreground"
              >
                <span className="mt-1.5 size-1 shrink-0 rounded-full bg-primary/70" />
                {insight}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}

export function AnalysisTab({
  runId,
  projectId = null,
  enabled,
  active,
  fallbackQuery,
  focusClusterId,
  focusClusterToken,
  onGenerateBrief,
  onCreateBriefKeyword,
}: {
  runId: number;
  projectId?: number | null;
  enabled: boolean;
  active?: boolean;
  fallbackQuery?: string | null;
  focusClusterId?: string | null;
  focusClusterToken?: number;
  onGenerateBrief?: (cluster: AnalysisCluster) => void;
  onCreateBriefKeyword?: (keyword: string) => void;
}) {
  const analysisQuery = useRunAnalysis(runId, enabled);
  const [section, setSection] = useState<AnalysisSection>("gaps");

  useEffect(() => {
    if (!focusClusterId) return;
    setSection("clusters");
  }, [focusClusterId, focusClusterToken]);

  if (!enabled) return <AnalysisPending active={Boolean(active)} />;

  if (analysisQuery.isLoading) {
    return (
      <div className="space-y-3">
        <div className="grid gap-2 sm:grid-cols-3 xl:grid-cols-6">
          {Array.from({ length: 6 }).map((_, index) => (
            <Skeleton key={index} className="h-20 w-full" />
          ))}
        </div>
        <Skeleton className="h-28 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  if (analysisQuery.error) {
    return <ErrorState error={analysisQuery.error} onRetry={() => void analysisQuery.refetch()} />;
  }

  const analysis = analysisQuery.data;
  if (!analysis) return <AnalysisPending active={false} />;

  const excluded = analysis.excluded_keywords ?? [];
  const excludedTotal =
    analysis.summary.excluded_count ??
    (analysis.summary.excluded_by_reason
      ? Object.values(analysis.summary.excluded_by_reason).reduce((sum, count) => sum + count, 0)
      : excluded.length);
  const hasRows =
    analysis.keywords.length > 0 ||
    analysis.gaps.length > 0 ||
    analysis.clusters.length > 0 ||
    analysis.coverage_matrix.rows.length > 0 ||
    analysis.serp_patterns.top_size > 0 ||
    (analysis.quick_wins?.length ?? 0) > 0 ||
    (analysis.opportunities?.length ?? 0) > 0;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3 rounded-xl border border-border bg-surface-2 px-4 py-3">
        <div className="min-w-0">
          <p className="text-[10px] text-subtle">
            Детерминированный анализ
          </p>
          <h4 className="mt-1 truncate text-[13px] font-semibold text-foreground">
            {analysis.query ?? fallbackQuery ?? "Без запроса"}
          </h4>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge variant="outline" className="font-normal">
            свой сайт: {analysis.own_domain ?? "не задан"}
          </Badge>
          {analysis.own_domain ? (
            analysis.own_position !== null ? (
              <Badge variant="info" className="font-normal">
                позиция {analysis.own_position}
              </Badge>
            ) : (
              <Badge variant="secondary" className="font-normal">
                нет в выдаче
              </Badge>
            )
          ) : null}
          <Badge variant="secondary" className="font-normal">
            {analysis.competitors.length} конкурентов
          </Badge>
        </div>
      </div>

      <AnalysisOverview analysis={analysis} />

      {analysis.pipeline && analysis.pipeline.length > 0 ? (
        <AnalysisPipeline steps={analysis.pipeline} />
      ) : (
        <AnalysisDataSources />
      )}

      <div className="grid items-start gap-4 xl:grid-cols-[1fr_360px]">
        <AnalysisHowTo onSection={setSection} />
        <div className="rounded-xl border border-warning/15 bg-warning/[0.03] px-4 py-3">
          <div className="flex items-center gap-1.5 text-[10px] text-warning/80">
            <AlertTriangle className="size-3" />
            С чего начать
          </div>
          <p className="mt-1.5 text-[11px] leading-relaxed text-muted-foreground">
            Сначала закройте high-разрывы: они дают быстрый рост охвата. Затем соберите страницы
            по кластерам и сверьте мета с паттернами выдачи.
          </p>
        </div>
      </div>

      {hasRows || excludedTotal > 0 ? (
        <Tabs value={section} onValueChange={(value) => setSection(value as AnalysisSection)}>
          <TabsList className="h-auto w-full justify-start overflow-x-auto scrollbar-none">
            <TabsTrigger value="gaps" className={SECTION_TRIGGER_CLASS}>
              Gaps
              <SectionCount value={analysis.gaps.length} />
            </TabsTrigger>
            <TabsTrigger value="opportunities" className={SECTION_TRIGGER_CLASS}>
              Свободный спрос
              <SectionCount value={analysis.opportunities?.length ?? 0} />
            </TabsTrigger>
            <TabsTrigger value="keywords" className={SECTION_TRIGGER_CLASS}>
              Ключи
              <SectionCount value={analysis.keywords.length} />
            </TabsTrigger>
            <TabsTrigger value="clusters" className={SECTION_TRIGGER_CLASS}>
              Кластеры
              <SectionCount value={analysis.clusters.length} />
            </TabsTrigger>
            <TabsTrigger value="coverage" className={SECTION_TRIGGER_CLASS}>
              Матрица
              <SectionCount value={analysis.coverage_matrix.rows.length} />
            </TabsTrigger>
            <TabsTrigger value="serp" className={SECTION_TRIGGER_CLASS}>
              SERP
            </TabsTrigger>
            <TabsTrigger value="quick-wins" className={SECTION_TRIGGER_CLASS}>
              Быстрые победы
              <SectionCount value={analysis.quick_wins?.length ?? 0} />
            </TabsTrigger>
            <TabsTrigger value="url-keywords" className={SECTION_TRIGGER_CLASS}>
              URL-ключи
            </TabsTrigger>
            <TabsTrigger value="excluded" className={SECTION_TRIGGER_CLASS}>
              Отсеяно
              <SectionCount value={excludedTotal} />
            </TabsTrigger>
          </TabsList>

          <TabsContent value="gaps" className="mt-3">
            <AnalysisGaps gaps={analysis.gaps} keywords={analysis.keywords} />
          </TabsContent>
          <TabsContent value="opportunities" className="mt-3">
            <AnalysisOpportunities
              opportunities={analysis.opportunities ?? []}
              onCreateBrief={onCreateBriefKeyword}
            />
          </TabsContent>
          <TabsContent value="keywords" className="mt-3">
            <AnalysisKeywords keywords={analysis.keywords} />
          </TabsContent>
          <TabsContent value="clusters" className="mt-3">
            <AnalysisClusters
              clusters={analysis.clusters}
              onGenerateBrief={onGenerateBrief}
              focusClusterId={focusClusterId}
              focusClusterToken={focusClusterToken}
            />
          </TabsContent>
          <TabsContent value="coverage" className="mt-3">
            <AnalysisCoverage matrix={analysis.coverage_matrix} />
          </TabsContent>
          <TabsContent value="serp" className="mt-3">
            <AnalysisSerp
              patterns={analysis.serp_patterns}
              projectId={projectId}
              query={analysis.query ?? fallbackQuery ?? null}
            />
          </TabsContent>
          <TabsContent value="quick-wins" className="mt-3">
            <AnalysisQuickWins items={analysis.quick_wins ?? []} />
          </TabsContent>
          <TabsContent value="url-keywords" className="mt-3">
            <UrlKeywordsPanel projectId={projectId} />
          </TabsContent>
          <TabsContent value="excluded" className="mt-3">
            <AnalysisExcluded
              items={excluded}
              excludedByReason={analysis.summary.excluded_by_reason}
            />
          </TabsContent>
        </Tabs>
      ) : (
        <EmptyState
          icon={Sparkles}
          title="Анализ пока пуст"
          description={
            analysis.summary.insights[0] ??
            "Недостаточно данных для ключей, разрывов и кластеров. Проверьте источники и повторите прогон."
          }
          compact
        />
      )}
    </div>
  );
}
