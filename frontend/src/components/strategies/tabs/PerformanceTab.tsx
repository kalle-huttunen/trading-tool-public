import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Card } from "../../Card";
import { useStrategyEquity } from "../../../api/hooks/useStrategyEquity";

interface PerformanceTabProps {
  name: string;
}

interface MergedRow {
  asof: string;
  live?: number;
  paper?: number;
}

function mergeRows(
  live: { asof: string; equity: string }[],
  paper: { asof: string; equity: string }[],
): MergedRow[] {
  const byAsof = new Map<string, MergedRow>();
  for (const r of live) {
    byAsof.set(r.asof, { asof: r.asof, live: Number(r.equity) });
  }
  for (const r of paper) {
    const existing = byAsof.get(r.asof) ?? { asof: r.asof };
    existing.paper = Number(r.equity);
    byAsof.set(r.asof, existing);
  }
  return Array.from(byAsof.values()).sort((a, b) =>
    a.asof.localeCompare(b.asof),
  );
}

export function PerformanceTab({ name }: PerformanceTabProps) {
  const { data, isLoading, isError } = useStrategyEquity(name);
  if (isLoading) return <p className="text-text-muted text-sm">Loading…</p>;
  if (isError || !data) {
    return <p className="text-text-muted text-sm">Failed to load equity.</p>;
  }
  const rows = mergeRows(data.live, data.paper);
  if (rows.length === 0) {
    return (
      <p className="text-text-muted text-sm">
        No snapshots yet — the curve appears after the first EOD run.
      </p>
    );
  }
  return (
    <Card title="Equity (live + paper twin overlay)">
      <div className="h-80">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={rows} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
            <defs>
              <linearGradient id="perfLive" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="rgb(52 211 153)" stopOpacity={0.4} />
                <stop offset="100%" stopColor="rgb(52 211 153)" stopOpacity={0} />
              </linearGradient>
              <linearGradient id="perfPaper" x1="0" y1="0" x2="0" y2="1">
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
              fill="url(#perfLive)"
              strokeWidth={2}
              name="Live"
            />
            <Area
              type="monotone"
              dataKey="paper"
              stroke="rgb(148 163 184)"
              fill="url(#perfPaper)"
              strokeWidth={2}
              name="Paper twin"
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </Card>
  );
}
