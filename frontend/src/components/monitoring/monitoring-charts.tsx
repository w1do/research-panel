import { ChartNoAxesColumn, Eye, TrendingDown, type LucideIcon } from "lucide-react";
import { useMemo, type ReactNode } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { MonitoringSeries } from "@/api/types";
import { formatDate, formatPercent } from "@/lib/format";
import { cn } from "@/lib/utils";

const PALETTE = [
  "#22d3ee",
  "#a78bfa",
  "#38bdf8",
  "#f472b6",
  "#2dd4bf",
  "#fb923c",
  "#facc15",
  "#94a3b8",
  "#818cf8",
  "#4ade80",
];

const TOOLTIP_STYLE = {
  background: "#080d17",
  border: "1px solid rgba(255,255,255,0.1)",
  borderRadius: 12,
  fontSize: 12,
  color: "#e2e8f0",
  boxShadow: "0 18px 50px -20px #000",
} as const;

const AXIS_STYLE = { fontSize: 11, fill: "hsl(215 18% 58%)" } as const;

type ChartRow = Record<string, string | number | null> & { date: string };

function ChartFrame({
  title,
  description,
  icon: Icon,
  children,
  className,
}: {
  title: string;
  description: string;
  icon: LucideIcon;
  children: ReactNode;
  className?: string;
}) {
  return (
    <Card className={cn("overflow-hidden", className)}>
      <CardHeader className="pb-2">
        <div className="flex items-center gap-2">
          <Icon className="size-4 text-primary" />
          <CardTitle className="text-sm">{title}</CardTitle>
        </div>
        <CardDescription className="text-xs">{description}</CardDescription>
      </CardHeader>
      <div className="h-[248px] px-2 pb-4">{children}</div>
    </Card>
  );
}

function FlatPlaceholder({ note }: { note: string }) {
  const data = Array.from({ length: 8 }, (_, index) => ({ index, value: 0 }));
  return (
    <div className="relative h-full w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
          <YAxis hide domain={[0, 1]} />
          <XAxis dataKey="index" hide />
          <Line
            type="monotone"
            dataKey="value"
            stroke="hsl(215 25% 30%)"
            strokeDasharray="5 6"
            strokeWidth={1.5}
            dot={false}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
      <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
        <p className="rounded-full border border-white/[0.07] bg-[#05080f]/80 px-3 py-1 text-[11px] text-muted-foreground">
          {note}
        </p>
      </div>
    </div>
  );
}

function domainColor(domain: string, ownDomain: string | null, index: number): string {
  if (domain === ownDomain) return "#22d3ee";
  return PALETTE[(index + 1) % PALETTE.length];
}

interface MonitoringChartsProps {
  series: MonitoringSeries;
}

export function MonitoringCharts({ series }: MonitoringChartsProps) {
  const { dates, domains, positions, visibility, keywords } = useMemo(() => {
    const uniqueDates = Array.from(new Set(series.points.map((point) => point.date))).sort();
    const uniqueDomains = series.domains.length
      ? series.domains
      : Array.from(new Set(series.points.map((point) => point.domain)));
    const lookup = new Map(series.points.map((point) => [`${point.date}|${point.domain}`, point]));

    const positionRows: ChartRow[] = uniqueDates.map((date) => {
      const row: ChartRow = { date };
      for (const domain of uniqueDomains) {
        const point = lookup.get(`${date}|${domain}`);
        row[domain] = point?.avg_position ?? null;
      }
      return row;
    });

    const visibilityRows = uniqueDates.map((date) => {
      const row: ChartRow = { date };
      for (const domain of uniqueDomains) {
        const point = lookup.get(`${date}|${domain}`);
        row[domain] = point?.visibility ?? null;
      }
      return row;
    });

    const keywordRows: ChartRow[] = uniqueDates.map((date) => {
      const row: ChartRow = { date };
      for (const domain of uniqueDomains) {
        const point = lookup.get(`${date}|${domain}`);
        row[domain] = point?.keywords_count ?? null;
      }
      return row;
    });

    return {
      dates: uniqueDates,
      domains: uniqueDomains,
      positions: positionRows,
      visibility: visibilityRows,
      keywords: keywordRows,
    };
  }, [series]);

  const hasData = series.points.length > 0;

  const commonTooltip = {
    contentStyle: TOOLTIP_STYLE,
    labelStyle: { color: "#94a3b8", marginBottom: 4 },
    itemStyle: { color: "#e2e8f0" },
  };

  const legendStyle = {
    wrapperStyle: { fontSize: 11, color: "hsl(215 18% 64%)", paddingTop: 6 },
  };

  return (
    <div className="space-y-4">
      <div className="grid gap-4 xl:grid-cols-3">
        <ChartFrame
          title="Средняя позиция по доменам"
          description={
            hasData
              ? `${domains.length} доменов · ${dates.length} срезов · 1 сверху`
              : "Ось инвертирована: выше — лучше"
          }
          icon={TrendingDown}
          className="xl:col-span-2"
        >
          {hasData ? (
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={positions} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 4" vertical={false} />
                <XAxis
                  dataKey="date"
                  tickFormatter={formatDate}
                  tick={AXIS_STYLE}
                  tickLine={false}
                  axisLine={false}
                />
                <YAxis
                  reversed
                  tick={AXIS_STYLE}
                  tickLine={false}
                  axisLine={false}
                  allowDecimals={false}
                  width={42}
                />
                <Tooltip
                  {...commonTooltip}
                  labelFormatter={(value) => formatDate(String(value))}
                  formatter={(value, name) => [
                    typeof value === "number" ? `позиция ${value}` : "—",
                    String(name),
                  ]}
                />
                <Legend {...legendStyle} />
                {domains.map((domain, index) => (
                  <Line
                    key={domain}
                    type="monotone"
                    dataKey={domain}
                    name={domain}
                    stroke={domainColor(domain, series.own_domain, index)}
                    strokeWidth={domain === series.own_domain ? 2.6 : 1.4}
                    strokeOpacity={domain === series.own_domain ? 1 : 0.7}
                    dot={false}
                    connectNulls
                    isAnimationActive={false}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <FlatPlaceholder note="Данных для графика пока нет" />
          )}
        </ChartFrame>

        <ChartFrame title="Видимость" description="Видимость домена, %" icon={Eye}>
          {hasData ? (
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={visibility} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 4" vertical={false} />
                <XAxis
                  dataKey="date"
                  tickFormatter={formatDate}
                  tick={AXIS_STYLE}
                  tickLine={false}
                  axisLine={false}
                />
                <YAxis
                  tick={AXIS_STYLE}
                  tickLine={false}
                  axisLine={false}
                  width={44}
                  tickFormatter={(value) => `${value}%`}
                />
                <Tooltip
                  {...commonTooltip}
                  labelFormatter={(value) => formatDate(String(value))}
                  formatter={(value, name) => [
                    typeof value === "number" ? formatPercent(value) : "—",
                    String(name),
                  ]}
                />
                <Legend {...legendStyle} />
                {domains.map((domain, index) => (
                  <Line
                    key={domain}
                    type="monotone"
                    dataKey={domain}
                    name={domain}
                    stroke={domainColor(domain, series.own_domain, index)}
                    strokeWidth={domain === series.own_domain ? 2.4 : 1.2}
                    strokeOpacity={domain === series.own_domain ? 1 : 0.55}
                    dot={false}
                    connectNulls
                    isAnimationActive={false}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <FlatPlaceholder note="Нет данных о видимости" />
          )}
        </ChartFrame>

        <ChartFrame
          title="Число ключей"
          description="Ключи в семантике домена"
          icon={ChartNoAxesColumn}
          className="xl:col-span-3"
        >
          {hasData ? (
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={keywords} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 4" vertical={false} />
                <XAxis
                  dataKey="date"
                  tickFormatter={formatDate}
                  tick={AXIS_STYLE}
                  tickLine={false}
                  axisLine={false}
                />
                <YAxis
                  tick={AXIS_STYLE}
                  tickLine={false}
                  axisLine={false}
                  width={44}
                  allowDecimals={false}
                />
                <Tooltip
                  {...commonTooltip}
                  labelFormatter={(value) => formatDate(String(value))}
                  formatter={(value, name) => [String(value), String(name)]}
                />
                <Legend {...legendStyle} />
                {domains.map((domain, index) => (
                  <Line
                    key={domain}
                    type="monotone"
                    dataKey={domain}
                    name={domain}
                    stroke={domainColor(domain, series.own_domain, index)}
                    strokeWidth={domain === series.own_domain ? 2.4 : 1.3}
                    strokeOpacity={domain === series.own_domain ? 1 : 0.6}
                    dot={false}
                    connectNulls
                    isAnimationActive={false}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <FlatPlaceholder note="Нет данных о ключах" />
          )}
        </ChartFrame>
      </div>
    </div>
  );
}
