import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { DashboardEquityPoint } from "../../types/dashboard";
import {
  CHART_COLORS,
  CHART_TOOLTIP_STYLE,
  PADDED_EQUITY_DOMAIN,
} from "../../lib/chartTheme";
import { formatCompactMoney, formatMoney } from "../../lib/format";

interface EquityCurveProps {
  points: DashboardEquityPoint[];
  currency?: string;
}

interface ChartRow {
  asof: string;
  live?: number;
  paper?: number;
}

export function EquityCurve({ points, currency = "USD" }: EquityCurveProps) {
  if (points.length === 0) {
    return (
      <p className="text-text-muted text-sm">
        No snapshots yet. The equity curve appears after the first EOD run.
      </p>
    );
  }
  const hasLive = points.some((p) => Number(p.equity_live) > 0);
  const hasPaper = points.some((p) => Number(p.equity_paper) > 0);

  const data: ChartRow[] = points.map((pt) => ({
    asof: pt.asof,
    ...(hasLive ? { live: Number(pt.equity_live) } : {}),
    ...(hasPaper ? { paper: Number(pt.equity_paper) } : {}),
  }));

  return (
    <div className="h-56">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: 8 }}>
          <defs>
            <linearGradient id="liveGradient" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={CHART_COLORS.positive} stopOpacity={0.35} />
              <stop offset="100%" stopColor={CHART_COLORS.positive} stopOpacity={0} />
            </linearGradient>
            <linearGradient id="paperGradient" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={CHART_COLORS.muted} stopOpacity={0.25} />
              <stop offset="100%" stopColor={CHART_COLORS.muted} stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="3 3" />
          <XAxis
            dataKey="asof"
            stroke={CHART_COLORS.axis}
            fontSize={12}
            minTickGap={24}
          />
          <YAxis
            stroke={CHART_COLORS.axis}
            fontSize={12}
            width={68}
            domain={PADDED_EQUITY_DOMAIN}
            tickFormatter={(v: number) => formatCompactMoney(v, currency)}
          />
          <Tooltip
            contentStyle={CHART_TOOLTIP_STYLE}
            formatter={(value: unknown, name: unknown) => [
              formatMoney(Number(value), currency, 2),
              String(name ?? ""),
            ]}
          />
          <Legend wrapperStyle={{ fontSize: 12, paddingTop: 8 }} />
          {hasLive ? (
            <Area
              type="monotone"
              dataKey="live"
              stroke={CHART_COLORS.positive}
              fill="url(#liveGradient)"
              strokeWidth={2}
              isAnimationActive={false}
              name="Live equity"
            />
          ) : null}
          {hasPaper ? (
            <Area
              type="monotone"
              dataKey="paper"
              stroke={CHART_COLORS.muted}
              fill="url(#paperGradient)"
              strokeWidth={2}
              isAnimationActive={false}
              name="Paper equity (excl. twins)"
            />
          ) : null}
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
