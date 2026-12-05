import { AlertTriangle, ArrowRight, RotateCw } from "lucide-react";
import { Link } from "react-router";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { describeLlmError } from "@/lib/llm-errors";
import { ROUTES, routeTo } from "@/lib/routes";

interface LlmErrorNoticeProps {
  code?: string | null;
  message?: string | null;
  onRetry?: () => void;
  projectId?: number | null;
  retryLabel?: string;
  isRetrying?: boolean;
}

export function LlmErrorNotice({
  code,
  message,
  onRetry,
  projectId,
  retryLabel = "Повторить",
  isRetrying = false,
}: LlmErrorNoticeProps) {
  const info = describeLlmError(code, message);

  return (
    <div
      role="alert"
      className="rounded-xl border border-destructive/25 bg-destructive/[0.06] p-4"
    >
      <div className="flex items-start gap-3">
        <AlertTriangle className="mt-0.5 size-4 shrink-0 text-destructive" />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <p className="text-sm font-medium text-foreground">{info.title}</p>
            {code ? (
              <Badge variant="outline" className="font-mono text-[10px]">
                {code}
              </Badge>
            ) : null}
          </div>
          <p className="mt-1 text-sm leading-relaxed text-muted-foreground">{info.description}</p>
          {info.showRaw && message ? (
            <div className="mt-2">
              <p className="text-[10px] uppercase tracking-[0.14em] text-muted-foreground/60">
                Сохранённый ответ
              </p>
              <pre className="mt-1 max-h-40 overflow-auto whitespace-pre-wrap rounded-lg border border-white/[0.07] bg-black/25 px-2.5 py-2 font-mono text-[10px] leading-relaxed text-muted-foreground">
                {message}
              </pre>
            </div>
          ) : null}
          <div className="mt-3 flex flex-wrap gap-2">
            {info.action === "settings" ? (
              <Button asChild variant="secondary" size="sm">
                <Link to={routeTo(ROUTES.settings, { project: projectId, tab: "llm" })}>
                  Настроить LLM
                  <ArrowRight />
                </Link>
              </Button>
            ) : null}
            {info.action === "retry" && onRetry ? (
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={onRetry}
                disabled={isRetrying}
              >
                <RotateCw className={isRetrying ? "animate-spin" : undefined} />
                {retryLabel}
              </Button>
            ) : null}
          </div>
        </div>
      </div>
    </div>
  );
}
