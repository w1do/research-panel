import { Activity } from "lucide-react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart as RechartsLineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { EmptyState } from "@/components/common/empty-state";
import type { DomainMetric } from "@/api/types";
import { formatNumber } from "@/lib/format";
import { formatMonthLabel } from "@/lib/semrush";

const TRAFFIC_COLOR = "#68A0F8";
const POSITIONS_COLOR = "#B898F8";

const TOOLTIP_STYLE = {
  background: "#2A2A2C",
  border: "1px solid #3A3A3C",
  borderRadius: 12,
  padding: "6px 10px",
  fontSize: 10,
  color: "#FFFFFF",
} as const;

const AXIS_STYLE = { fontSize: 9, fill: "#7D7D7E" } as const;

interface DomainHistoryChartProps {
  history: DomainMetric[];
}

export function DomainHistoryChart({ history }: DomainHistoryChartProps) {
  if (history.length === 0) {
    return (
      <EmptyState
        icon={Activity}
        title="История домена пуста"
        description="SemRush ещё не вернул месячные данные по домену."
        compact
      />
    );
  }

  const data = history.map((item) => ({
    month: item.month,
    label: formatMonthLabel(item.month),
    traffic: item.organic_traffic,
    positions: item.organic_positions,
  }));

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-muted-foreground">
        <span>Органический трафик и позиции по месяцам</span>
        <span className="flex items-center gap-3">
          <span className="inline-flex items-center gap-1.5">
            <span className="size-2 rounded-sm bg-blue" aria-hidden />
            трафик
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="size-2 rounded-sm bg-lavender" aria-hidden />
            позиции
          </span>
        </span>
      </div>
      <div className="h-[220px] w-full" role="img" aria-label="История обзора домена по месяцам">
        <ResponsiveContainer width="100%" height="100%">
          <RechartsLineChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid strokeDasharray="2 4" vertical={false} />
            <XAxis
              dataKey="label"
              tick={AXIS_STYLE}
              tickLine={false}
              axisLine={false}
            />
            <YAxis
              yAxisId="traffic"
              tick={AXIS_STYLE}
              tickLine={false}
              axisLine={false}
              width={48}
              tickFormatter={(value: number) => formatNumber(value)}
            />
            <YAxis
              yAxisId="positions"
              orientation="right"
              tick={AXIS_STYLE}
              tickLine={false}
              axisLine={false}
              width={40}
              allowDecimals={false}
            />
            <Tooltip
              contentStyle={TOOLTIP_STYLE}
              labelStyle={{ color: "#9A9A9B", fontSize: 9, marginBottom: 2 }}
              itemStyle={{ color: "#FFFFFF", fontSize: 10 }}
              labelFormatter={(value) => String(value)}
              formatter={(value, name) => [
                typeof value === "number" ? formatNumber(value) : "—",
                name === "traffic" ? "трафик" : "позиции",
              ]}
            />
            <Legend
              wrapperStyle={{ fontSize: 9, color: "#9A9A9B", paddingTop: 4 }}
              iconType="circle"
              iconSize={6}
              formatter={(value) => (value === "traffic" ? "Трафик" : "Позиции")}
            />
            <Line
              yAxisId="traffic"
              type="monotone"
              dataKey="traffic"
              name="traffic"
              stroke={TRAFFIC_COLOR}
              strokeWidth={2}
              dot={false}
              activeDot={{ r: 2.5 }}
              connectNulls
              isAnimationActive={false}
            />
            <Line
              yAxisId="positions"
              type="monotone"
              dataKey="positions"
              name="positions"
              stroke={POSITIONS_COLOR}
              strokeWidth={2}
              dot={false}
              activeDot={{ r: 2.5 }}
              connectNulls
              isAnimationActive={false}
            />
          </RechartsLineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
