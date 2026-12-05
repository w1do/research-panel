import { Braces, Globe2, Link2, Tags } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import type { CompetitorAnalysis } from "@/api/types";
import type { RunDetail } from "@/api/types";
import { formatParamValue } from "@/lib/format";

const PARAM_LABELS: Record<string, string> = {
  region: "Регион",
  city: "Город",
  language: "Язык",
  search_engine: "Поиск",
  device: "Устройство",
  serp_type: "Выдача",
  top: "Глубина",
  competitors: "Конкуренты",
};

function OwnSiteCard({ own }: { own: CompetitorAnalysis }) {
  const title = own.meta_title ?? own.title;
  const description = own.meta_description ?? own.description;
  return (
    <div className="glass-panel p-4">
      <div className="flex items-center justify-between gap-2">
        <p className="flex items-center gap-1.5 text-[11px] uppercase tracking-[0.14em] text-primary">
          <Globe2 className="size-3.5" />
          Наш сайт
        </p>
        <div className="flex items-center gap-1.5">
          {own.position !== null ? (
            <Badge variant="default" className="font-normal">
              позиция #{own.position}
            </Badge>
          ) : (
            <Badge variant="secondary" className="font-normal">
              вне ТОП-10
            </Badge>
          )}
          {own.is_registry ? (
            <Badge variant="violet" className="font-normal">
              реестр
            </Badge>
          ) : null}
        </div>
      </div>
      <p className="mt-2 font-display text-sm font-semibold text-foreground">{own.domain}</p>
      <p className="mt-1 line-clamp-2 text-xs font-medium text-foreground/85">
        {title || "Title не определён"}
      </p>
      <p className="mt-1 line-clamp-2 text-[11px] leading-relaxed text-muted-foreground">
        {description || "Description не определён"}
      </p>
      {own.h1 ? (
        <p className="mt-2 text-[11px] text-muted-foreground">
          <span className="text-muted-foreground/60">H1:</span> {own.h1}
        </p>
      ) : null}
      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        <Badge variant="outline" className="font-normal">
          {own.keywords_count} ключей
        </Badge>
        {own.keywords.slice(0, 3).map((keyword) => (
          <span
            key={keyword.keyword}
            className="rounded border border-white/[0.07] bg-white/[0.02] px-1.5 py-0.5 text-[10px] text-muted-foreground"
            title={keyword.volume ? `Частотность: ${keyword.volume}` : undefined}
          >
            {keyword.keyword}
          </span>
        ))}
        {own.keywords.length > 3 ? (
          <span className="text-[10px] text-muted-foreground/60">+{own.keywords.length - 3}</span>
        ) : null}
      </div>
    </div>
  );
}

function RelatedCard({ related }: { related: RunDetail["related"] }) {
  const groups = [
    { label: "Вопросы", icon: Link2, items: related.questions },
    { label: "Связанные поиски", icon: Tags, items: related.searches },
    { label: "Подсказки", icon: Tags, items: related.suggestions },
  ].filter((group) => group.items.length > 0);

  if (groups.length === 0) return null;

  return (
    <div className="glass-panel p-4">
      <p className="flex items-center gap-1.5 text-[11px] uppercase tracking-[0.14em] text-accent">
        <Link2 className="size-3.5" />
        Связанный спрос
      </p>
      <div className="mt-3 space-y-3">
        {groups.map((group) => (
          <div key={group.label}>
            <p className="flex items-center gap-1 text-[10px] uppercase tracking-[0.12em] text-muted-foreground/60">
              <group.icon className="size-3" />
              {group.label}
              <span className="tabular-nums">· {group.items.length}</span>
            </p>
            <div className="mt-1.5 flex max-h-24 flex-wrap gap-1 overflow-y-auto">
              {group.items.map((item) => (
                <span
                  key={item}
                  className="rounded-full border border-white/[0.06] bg-white/[0.02] px-2 py-0.5 text-[10px] text-muted-foreground"
                >
                  {item}
                </span>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function RunContextBlocks({ run }: { run: RunDetail }) {
  const params = Object.entries(run.params).filter(([, value]) => value !== null && value !== "");
  const hasRelated =
    run.related.questions.length + run.related.searches.length + run.related.suggestions.length > 0;

  if (!run.own && !hasRelated && params.length === 0) return null;

  return (
    <div className="grid items-start gap-3 lg:grid-cols-2 xl:grid-cols-3">
      {run.own ? <OwnSiteCard own={run.own} /> : null}
      {hasRelated ? <RelatedCard related={run.related} /> : null}
      {params.length > 0 ? (
        <div className="glass-panel p-4">
          <p className="flex items-center gap-1.5 text-[11px] uppercase tracking-[0.14em] text-muted-foreground">
            <Braces className="size-3.5" />
            Параметры прогона
          </p>
          <dl className="mt-3 space-y-1.5">
            {params.map(([key, value]) => (
              <div key={key} className="flex items-baseline justify-between gap-3 text-[11px]">
                <dt className="text-muted-foreground/70">{PARAM_LABELS[key] ?? key}</dt>
                <dd className="max-w-[60%] truncate text-right font-medium text-foreground/85" title={formatParamValue(value)}>
                  {formatParamValue(value)}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      ) : null}
    </div>
  );
}
