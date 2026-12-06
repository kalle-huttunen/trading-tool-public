import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { DashboardEquityPoint } from "../../types/dashboard";

interface EquityCurveProps {
  points: DashboardEquityPoint[];
}

interface ChartRow {
  asof: string;
  live: number;
  paper: number;
}

function toChartRow(pt: DashboardEquityPoint): ChartRow {
  return {
    asof: pt.asof,
    live: Number(pt.equity_live),
    paper: Number(pt.equity_paper),
  };
}

export function EquityCurve({ points }: EquityCurveProps) {
  if (points.length === 0) {
    return (
      <p className="text-text-muted text-sm">
        No snapshots yet — the equity curve appears after the first EOD run.
      </p>
    );
  }
  const data = points.map(toChartRow);
  return (
    <div className="h-72">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
          <defs>
            <linearGradient id="liveGradient" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="rgb(52 211 153)" stopOpacity={0.4} />
              <stop offset="100%" stopColor="rgb(52 211 153)" stopOpacity={0} />
            </linearGradient>
            <linearGradient id="paperGradient" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="rgb(148 163 184)" stopOpacity={0.3} />
              <stop offset="100%" stopColor="rgb(148 163 184)" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid stroke="rgb(51 65 85)" strokeDasharray="3 3" />
          <XAxis dataKey="asof" stroke="rgb(148 163 184)" fontSize={12} />
          <YAxis stroke="rgb(148 163 184)" fontSize={12} />
          <Tooltip
            contentStyle={{
              background: "rgb(15 23 42)",
              border: "1px solid rgb(51 65 85)",
              borderRadius: 8,
              color: "rgb(226 232 240)",
              fontSize: 12,
            }}
          />
          <Area
            type="monotone"
            dataKey="live"
            stroke="rgb(52 211 153)"
            fill="url(#liveGradient)"
            strokeWidth={2}
            name="Live"
          />
          <Area
            type="monotone"
            dataKey="paper"
            stroke="rgb(148 163 184)"
            fill="url(#paperGradient)"
            strokeWidth={2}
            name="Paper"
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
