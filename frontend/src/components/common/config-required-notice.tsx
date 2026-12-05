import { AlertTriangle, ArrowRight } from "lucide-react";
import { Link } from "react-router";

import { Button } from "@/components/ui/button";
import type { ConfigurationErrorCode } from "@/lib/errors";
import { ROUTES, routeTo } from "@/lib/routes";

interface ConfigRequiredNoticeProps {
  code: ConfigurationErrorCode;
  message?: string | null;
  projectId?: number | null;
}

export function ConfigRequiredNotice({ code, message, projectId }: ConfigRequiredNoticeProps) {
  const isLlm = code === "llm_not_configured";
  return (
    <div
      role="alert"
      className="flex flex-col gap-3 rounded-xl border border-warning/25 bg-warning/[0.05] px-4 py-3.5 sm:flex-row sm:items-center sm:justify-between"
    >
      <div className="flex items-start gap-3">
        <AlertTriangle className="mt-0.5 size-4 shrink-0 text-warning" />
        <div>
          <p className="text-sm font-medium text-foreground">
            {isLlm ? "LLM не настроен" : "Источники данных не настроены"}
          </p>
          <p className="mt-0.5 text-xs leading-relaxed text-muted-foreground">
            {message ||
              (isLlm
                ? "Добавьте ключ и модель LLM, чтобы получать рекомендации."
                : "Добавьте ключ хотя бы одного источника — SerpAPI, Keys.so или SemRush.")}
          </p>
        </div>
      </div>
      <Button asChild variant="secondary" size="sm" className="shrink-0">
        <Link to={routeTo(ROUTES.settings, { project: projectId, tab: isLlm ? "llm" : "serpapi" })}>
          Открыть настройки
          <ArrowRight />
        </Link>
      </Button>
    </div>
  );
}
