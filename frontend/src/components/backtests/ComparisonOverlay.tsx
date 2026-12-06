import { useQueries } from "@tanstack/react-query";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Card } from "../Card";
import { fetchBacktestDetail } from "../../api/backtests";

interface ComparisonOverlayProps {
  ids: number[];
}

const SERIES_COLORS = [
  "rgb(52 211 153)",
  "rgb(96 165 250)",
  "rgb(250 204 21)",
  "rgb(248 113 113)",
];

function asNum(s: string): number {
  return Number(s);
}

export function ComparisonOverlay({ ids }: ComparisonOverlayProps) {
  const queries = useQueries({
    queries: ids.map((id) => ({
      queryKey: ["backtests", "detail", id],
      queryFn: () => fetchBacktestDetail(id),
    })),
  });

  const allLoaded = queries.every((q) => q.data && !q.isPending);
  if (!allLoaded) {
    return (
      <Card title={`Comparison (${ids.length} selected)`}>
        <p className="text-text-muted text-sm">Loading…</p>
      </Card>
    );
  }

  type MergedRow = { asof: string } & Record<string, number | string>;
  const merged = new Map<string, MergedRow>();
  for (const q of queries) {
    if (!q.data) continue;
    const id = q.data.id;
    for (const p of q.data.equity_curve.points) {
      const row = merged.get(p.asof) ?? { asof: p.asof };
      row[`run_${id}`] = asNum(p.equity);
      merged.set(p.asof, row);
    }
  }
  const data = Array.from(merged.values()).sort((a, b) =>
    String(a.asof).localeCompare(String(b.asof)),
  );

  return (
    <Card title={`Comparison (${ids.length} selected)`}>
      <div className="h-72">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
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
            {ids.map((id, idx) => (
              <Line
                key={id}
                type="monotone"
                dataKey={`run_${id}`}
                stroke={SERIES_COLORS[idx % SERIES_COLORS.length]}
                strokeWidth={2}
                dot={false}
                name={`Run ${id}`}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </Card>
  );
}
