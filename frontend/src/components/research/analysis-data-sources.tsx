import { BarChart3, ChevronDown } from "lucide-react";

export function AnalysisDataSources() {
  return (
    <details className="group rounded-xl border border-border bg-surface-2 px-4 py-3">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-2 text-sm font-medium text-foreground">
        <span className="flex items-center gap-2">
          <BarChart3 className="size-4 text-subtle" />
          Как система получила эти данные
        </span>
        <ChevronDown className="size-4 text-muted-foreground transition-transform group-open:rotate-180" />
      </summary>
      <div className="mt-3 grid grid-cols-1 gap-3 text-[11px] leading-relaxed text-muted-foreground sm:grid-cols-2">
        <div>
          <p className="font-medium text-foreground">SERP</p>
          <p>ТОП-10 и мета — SerpAPI.</p>
        </div>
        <div>
          <p className="font-medium text-foreground">Ключи конкурентов</p>
          <p>Семантика и позиции — Keys.so и SemRush.</p>
        </div>
        <div>
          <p className="font-medium text-foreground">Анализ</p>
          <p>
            Релевантность, приоритет, gaps и кластеры считаются детерминированно по снимку, без
            LLM.
          </p>
        </div>
        <div>
          <p className="font-medium text-foreground">Бриф</p>
          <p>Структуру и текст брифа генерирует LLM на основе этого анализа.</p>
        </div>
      </div>
    </details>
  );
}
