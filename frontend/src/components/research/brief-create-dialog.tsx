import { Loader2, Sparkles } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { LlmErrorNotice } from "@/components/common/llm-error-notice";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useCreateBrief } from "@/api/hooks/use-briefs";
import type { AnalysisCluster, AnalysisPageType, ContentBrief } from "@/api/types";
import { getApiError } from "@/lib/errors";
import { PAGE_TYPE_LABELS } from "./analysis-labels";

export interface BriefLaunchRequest {
  clusterId?: string | null;
  keyword?: string | null;
  pageType?: AnalysisPageType | null;
}

interface BriefCreateDialogProps {
  runId: number;
  projectId: number | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  cluster?: AnalysisCluster | null;
  clusters?: AnalysisCluster[];
  initial?: BriefLaunchRequest | null;
  onCreated: (brief: ContentBrief) => void;
}

const PAGE_TYPES = Object.keys(PAGE_TYPE_LABELS) as AnalysisPageType[];

export function BriefCreateDialog({
  runId,
  projectId,
  open,
  onOpenChange,
  cluster,
  clusters = [],
  initial,
  onCreated,
}: BriefCreateDialogProps) {
  const createBrief = useCreateBrief(runId);
  const fixedClusterId = cluster?.id ?? initial?.clusterId ?? null;
  const canChooseCluster = !fixedClusterId && clusters.length > 0;
  const [keyword, setKeyword] = useState("");
  const [pageType, setPageType] = useState<AnalysisPageType>("service");
  const [model, setModel] = useState("");
  const [targetUrl, setTargetUrl] = useState("");
  const [clusterId, setClusterId] = useState<string>("none");
  const [keywordError, setKeywordError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setKeyword(cluster?.main_keyword ?? initial?.keyword ?? "");
    setPageType(cluster?.page_type ?? initial?.pageType ?? "service");
    setModel("");
    setTargetUrl("");
    setClusterId(fixedClusterId ?? "none");
    setKeywordError(null);
    createBrief.reset();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, cluster?.id, initial?.clusterId, initial?.keyword, initial?.pageType]);

  const handleClusterChange = (value: string) => {
    setClusterId(value);
    const selected = clusters.find((item) => item.id === value);
    if (selected) {
      setPageType(selected.page_type);
      if (!keyword.trim() || keyword === cluster?.main_keyword) setKeyword(selected.main_keyword);
    }
  };

  const handleSubmit = () => {
    setKeywordError(null);
    const target = keyword.trim();
    const effectiveCluster = fixedClusterId ?? (clusterId === "none" ? null : clusterId);
    if (!effectiveCluster && !target) {
      setKeywordError("Укажите ключ или выберите кластер");
      return;
    }

    const targetUrlValue = targetUrl.trim();
    createBrief.mutate(
      {
        cluster_id: effectiveCluster ?? undefined,
        keyword: target || undefined,
        page_type: pageType,
        model: model.trim() || undefined,
        ...(targetUrlValue ? { target_url: targetUrlValue } : {}),
      },
      {
        onSuccess: (brief) => {
          toast.success("Бриф создан", { description: brief.target_keyword });
          onOpenChange(false);
          onCreated(brief);
        },
      },
    );
  };

  const error = getApiError(createBrief.error);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Sparkles className="size-4 text-subtle" />
            Новый контент-бриф
          </DialogTitle>
          <DialogDescription>
            LLM соберёт структуру страницы, мета, FAQ и чек-лист по данным анализа.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          {canChooseCluster ? (
            <div className="space-y-2">
              <Label htmlFor="brief-cluster">Кластер</Label>
              <Select value={clusterId} onValueChange={handleClusterChange}>
                <SelectTrigger id="brief-cluster" aria-label="Кластер">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="none">Без кластера</SelectItem>
                  {clusters.map((item) => (
                    <SelectItem key={item.id} value={item.id}>
                      {item.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          ) : fixedClusterId ? (
            <div className="rounded-lg border border-border bg-surface-2 px-3 py-2 text-xs text-muted-foreground">
              Кластер: <span className="text-foreground">{cluster?.name ?? fixedClusterId}</span>
            </div>
          ) : null}

          <div className="space-y-2">
            <Label htmlFor="brief-keyword">Целевой ключ</Label>
            <Input
              id="brief-keyword"
              value={keyword}
              onChange={(event) => {
                setKeyword(event.target.value);
                if (keywordError) setKeywordError(null);
              }}
              placeholder="Например, пластиковые окна под ключ"
              aria-invalid={Boolean(keywordError)}
            />
            {keywordError ? (
              <p className="text-xs text-destructive">{keywordError}</p>
            ) : (
              <p className="text-[11px] text-muted-foreground">
                {fixedClusterId || clusterId !== "none"
                  ? "Можно оставить пустым — возьмём главный ключ кластера."
                  : "Для брифа без кластера ключ обязателен."}
              </p>
            )}
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="brief-page-type">Тип страницы</Label>
              <Select value={pageType} onValueChange={(value) => setPageType(value as AnalysisPageType)}>
                <SelectTrigger id="brief-page-type" aria-label="Тип страницы">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {PAGE_TYPES.map((value) => (
                    <SelectItem key={value} value={value}>
                      {PAGE_TYPE_LABELS[value]}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="brief-model">Модель</Label>
              <Input
                id="brief-model"
                value={model}
                onChange={(event) => setModel(event.target.value)}
                placeholder="По умолчанию"
                className="font-mono text-xs"
              />
            </div>
          </div>

          <div className="space-y-2">
            <Label htmlFor="brief-target-url">URL существующей страницы</Label>
            <Input
              id="brief-target-url"
              value={targetUrl}
              onChange={(event) => setTargetUrl(event.target.value)}
              placeholder="https://example.ru/uslugi/okna"
              className="font-mono text-xs"
              aria-describedby="brief-target-url-hint"
            />
            <p id="brief-target-url-hint" className="text-[11px] text-muted-foreground">
              Необязательно. Адрес уходит в промпт брифа, чтобы учесть ключи и позиции текущей
              страницы.
            </p>
          </div>

          {error ? (
            <LlmErrorNotice
              code={error.code}
              message={error.message}
              projectId={projectId}
              onRetry={handleSubmit}
              isRetrying={createBrief.isPending}
            />
          ) : null}
        </div>

        <DialogFooter>
          <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
            Отмена
          </Button>
          <Button type="button" onClick={handleSubmit} disabled={createBrief.isPending}>
            {createBrief.isPending ? <Loader2 className="animate-spin" /> : <Sparkles />}
            Создать бриф
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
