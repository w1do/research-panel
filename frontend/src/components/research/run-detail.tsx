import { AlertTriangle, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";

import { AnalysisTab } from "@/components/research/analysis-tab";
import { BriefCreateDialog, type BriefLaunchRequest } from "@/components/research/brief-create-dialog";
import { BriefsTab } from "@/components/research/briefs-tab";

import { KeywordsTab } from "@/components/research/keywords-tab";
import { MetaTab } from "@/components/research/meta-tab";
import { MissedTab } from "@/components/research/missed-tab";
import { RecommendationTab } from "@/components/research/recommendation-tab";
import { RunContextBlocks } from "@/components/research/run-context";
import { SerpTab } from "@/components/research/serp-tab";
import { SourceStatuses } from "@/components/research/source-statuses";
import { RunStatusBadge } from "@/components/common/status-badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { AnalysisCluster, RunDetail } from "@/api/types";
import { ACTIVE_RUN_STATUSES } from "@/lib/constants";
import { formatDateTime } from "@/lib/format";

function TabCount({ value }: { value: number }) {
  return (
    <span className="rounded bg-surface-3 px-1.5 py-0.5 text-[10px] tabular-nums text-muted-foreground">
      {value}
    </span>
  );
}

export function RunDetailView({ run }: { run: RunDetail }) {
  const isActive = ACTIVE_RUN_STATUSES.includes(run.status);
  const [activeTab, setActiveTab] = useState("analysis");
  const [briefLaunch, setBriefLaunch] = useState<{
    cluster?: AnalysisCluster | null;
    initial?: BriefLaunchRequest | null;
  } | null>(null);
  const [focusBriefId, setFocusBriefId] = useState<number | null>(null);
  const [clusterFocus, setClusterFocus] = useState<{ id: string; token: number } | null>(null);

  useEffect(() => {
    setBriefLaunch(null);
    setFocusBriefId(null);
    setClusterFocus(null);
  }, [run.id]);
  const competitors = run.competitors_analysis.map((analysis) => analysis.domain);
  const keywordsCount = run.keywords.length;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <RunStatusBadge status={run.status} />
            <span className="text-[11px] text-muted-foreground">
              {run.started_at ? formatDateTime(run.started_at) : "Ожидает запуска"}
              {run.finished_at ? ` → ${formatDateTime(run.finished_at)}` : ""}
            </span>
          </div>
          <h3 className="mt-1.5 text-[15px] font-semibold tracking-[-0.01em] text-foreground">
            {run.query_text ?? "Без запроса"}
          </h3>
        </div>
        <span className="text-[11px] tabular-nums text-subtle">#{run.id}</span>
      </div>

      {isActive ? (
        <div className="flex items-center gap-3 rounded-xl border border-border bg-surface-2 px-4 py-3">
          <Loader2 className="size-4 shrink-0 animate-spin text-primary" />
          <div className="min-w-0 flex-1">
            <p className="text-sm font-medium text-foreground">Прогон выполняется</p>
            <p className="mt-0.5 text-xs text-muted-foreground">
              Собираем выдачу, семантику и рекомендацию. Данные обновляются автоматически.
            </p>
          </div>
          <div className="hidden h-1 w-28 overflow-hidden rounded-full bg-surface-3 sm:block">
            <div className="h-full w-1/2 animate-shimmer rounded-full bg-gradient-to-r from-primary/40 to-primary" />
          </div>
        </div>
      ) : null}

      {run.status === "error" && run.error ? (
        <div className="flex items-start gap-3 rounded-xl border border-destructive/25 bg-destructive/[0.06] px-4 py-3">
          <AlertTriangle className="mt-0.5 size-4 shrink-0 text-destructive" />
          <div>
            <p className="text-sm font-medium text-foreground">Прогон завершился ошибкой</p>
            <p className="mt-0.5 text-xs leading-relaxed text-muted-foreground">{run.error}</p>
          </div>
        </div>
      ) : null}

      {run.degradation?.degraded ? (
        <div className="flex items-start gap-3 rounded-xl border border-warning/25 bg-warning/[0.06] px-4 py-3">
          <AlertTriangle className="mt-0.5 size-4 shrink-0 text-warning" />
          <div>
            <p className="text-sm font-medium text-foreground">Данные неполные</p>
            {run.degradation.notes.map((note) => (
              <p key={note} className="mt-0.5 text-xs leading-relaxed text-muted-foreground">
                {note}
              </p>
            ))}
          </div>
        </div>
      ) : null}

      <RunContextBlocks run={run} />

      <SourceStatuses statuses={run.source_statuses} />

      <Tabs value={activeTab} onValueChange={setActiveTab} className="w-full">
        <TabsList className="h-auto w-full justify-start overflow-x-auto scrollbar-none">
          <TabsTrigger value="analysis">Анализ</TabsTrigger>
          <TabsTrigger value="briefs">Брифы</TabsTrigger>
          <TabsTrigger value="serp">
            Выдача (ТОП-10)
            <TabCount value={run.serp.length} />
          </TabsTrigger>
          <TabsTrigger value="meta">
            Тайтлы и дескрипшены
            <TabCount value={run.competitors_analysis.length} />
          </TabsTrigger>
          <TabsTrigger value="keywords">
            Ключи конкурентов
            <TabCount value={keywordsCount} />
          </TabsTrigger>
          <TabsTrigger value="missed">
            Упущенные ключи и хвосты
            <TabCount value={run.missed_keywords.length} />
          </TabsTrigger>
          <TabsTrigger value="llm">Рекомендации LLM</TabsTrigger>
        </TabsList>

        <TabsContent value="analysis">
          <AnalysisTab
            runId={run.id}
            projectId={run.project_id}
            enabled={!isActive}
            active={isActive}
            fallbackQuery={run.query_text}
            focusClusterId={clusterFocus?.id}
            focusClusterToken={clusterFocus?.token}
            onGenerateBrief={(cluster) => setBriefLaunch({ cluster })}
            onCreateBriefKeyword={(keyword) => setBriefLaunch({ initial: { keyword } })}
          />
        </TabsContent>
        <TabsContent value="briefs">
          <BriefsTab
            key={run.id}
            runId={run.id}
            projectId={run.project_id}
            canCreate={!isActive}
            focusBriefId={focusBriefId}
            onFocusHandled={() => setFocusBriefId(null)}
          />
        </TabsContent>
        <TabsContent value="serp">
          <SerpTab items={run.serp} competitors={competitors} />
        </TabsContent>
        <TabsContent value="meta">
          <MetaTab analyses={run.competitors_analysis} recommendation={run.recommendation} />
        </TabsContent>
        <TabsContent value="keywords">
          <KeywordsTab keywords={run.keywords} />
        </TabsContent>
        <TabsContent value="missed">
          <MissedTab items={run.missed_keywords} />
        </TabsContent>
        <TabsContent value="llm">
          <RecommendationTab
            runId={run.id}
            recommendation={run.recommendation}
            recommendationsCount={run.recommendations_count}
            projectId={run.project_id}
            onCreateBrief={({ clusterId, pageType, keyword }) =>
              setBriefLaunch({ initial: { clusterId, pageType, keyword } })
            }
            onOpenCluster={(clusterId) => {
              setClusterFocus((current) => ({
                id: clusterId,
                token: (current?.token ?? 0) + 1,
              }));
              setActiveTab("analysis");
            }}
          />
        </TabsContent>
      </Tabs>

      <BriefCreateDialog
        runId={run.id}
        projectId={run.project_id}
        open={briefLaunch !== null}
        onOpenChange={(open) => {
          if (!open) setBriefLaunch(null);
        }}
        cluster={briefLaunch?.cluster ?? null}
        initial={briefLaunch?.initial ?? null}
        onCreated={(brief) => {
          setBriefLaunch(null);
          setFocusBriefId(brief.id);
          setActiveTab("briefs");
        }}
      />
    </div>
  );
}
