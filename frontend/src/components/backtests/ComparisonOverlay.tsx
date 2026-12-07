import { useQueries } from "@tanstack/react-query";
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
import { Card } from "../Card";
import { fetchBacktestDetail } from "../../api/backtests";
import type { BacktestRunSummary } from "../../types/backtests";
import {
  CHART_COLORS,
  CHART_TOOLTIP_STYLE,
  PADDED_EQUITY_DOMAIN,
  SERIES_PALETTE,
} from "../../lib/chartTheme";
import { formatCompactMoney, formatMoney } from "../../lib/format";

interface ComparisonOverlayProps {
  ids: number[];
  runs?: BacktestRunSummary[];
  currency?: string;
}

export function ComparisonOverlay({
  ids,
  runs = [],
  currency = "USD",
}: ComparisonOverlayProps) {
  const queries = useQueries({
    queries: ids.map((id) => ({
      queryKey: ["backtests", "detail", id],
      queryFn: () => fetchBacktestDetail(id),
    })),
  });

  const failed = queries.find((q) => q.isError);
  if (failed) {
    return (
      <Card title={`Comparison (${ids.length} selected)`}>
        <p className="text-negative text-sm">
          {(failed.error as Error)?.message ??
            "Failed to load one or more selected backtest runs."}
        </p>
      </Card>
    );
  }

  const allLoaded = queries.every((q) => q.data && !q.isPending);
  if (!allLoaded) {
    return (
      <Card title={`Comparison (${ids.length} selected)`}>
        <p className="text-text-muted text-sm">Loading…</p>
      </Card>
    );
  }

  const nameById = new Map<number, string>();
  for (const r of runs) {
    nameById.set(r.id, `#${r.id} ${r.strategy_name}`);
  }
  for (const q of queries) {
    if (q.data && !nameById.has(q.data.id)) {
      nameById.set(q.data.id, `#${q.data.id} ${q.data.strategy_name}`);
    }
  }

  type MergedRow = { asof: string } & Record<string, number | string>;
  const merged = new Map<string, MergedRow>();
  for (const q of queries) {
    if (!q.data) continue;
    const id = q.data.id;
    for (const p of q.data.equity_curve.points) {
      const row = merged.get(p.asof) ?? { asof: p.asof };
      row[`run_${id}`] = Number(p.equity);
      merged.set(p.asof, row);
    }
  }
  const data = Array.from(merged.values()).sort((a, b) =>
    String(a.asof).localeCompare(String(b.asof)),
  );

  return (
    <Card title={`Comparison (${ids.length} selected)`}>
      <div className="h-60">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart
            data={data}
            margin={{ top: 8, right: 12, bottom: 0, left: 8 }}
          >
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
              formatter={(value: unknown, seriesName: unknown) => [
                formatMoney(Number(value), currency, 2),
                String(seriesName ?? ""),
              ]}
            />
            <Legend wrapperStyle={{ fontSize: 12, paddingTop: 8 }} />
            {ids.map((id, idx) => (
              <Line
                key={id}
                type="monotone"
                dataKey={`run_${id}`}
                stroke={SERIES_PALETTE[idx % SERIES_PALETTE.length]}
                strokeWidth={2}
                dot={false}
                isAnimationActive={false}
                name={nameById.get(id) ?? `Run #${id}`}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </Card>
  );
}
