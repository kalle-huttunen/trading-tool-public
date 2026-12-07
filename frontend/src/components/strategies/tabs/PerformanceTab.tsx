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
import { Link } from "react-router-dom";
import { Card } from "../../Card";
import { useStrategyEquity } from "../../../api/hooks/useStrategyEquity";
import { useStrategyDrift } from "../../../api/hooks/useStrategyDrift";
import type { StrategyMode } from "../../../types/strategies";
import {
  CHART_COLORS,
  CHART_TOOLTIP_STYLE,
  PADDED_EQUITY_DOMAIN,
} from "../../../lib/chartTheme";
import {
  formatCompactMoney,
  formatMoney,
  formatPct,
  formatSignedPct,
  pnlToneClass,
} from "../../../lib/format";

interface PerformanceTabProps {
  name: string;
  mode?: StrategyMode;
  currency?: string;
  isPaperTwin?: boolean;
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

export function PerformanceTab({
  name,
  mode = "paper",
  currency = "USD",
  isPaperTwin = false,
}: PerformanceTabProps) {
  const { data, isLoading, isError } = useStrategyEquity(name);
  const isLive = (data?.mode ?? mode) === "live";
  const drift = useStrategyDrift(name, isLive);

  if (isLoading) return <p className="text-text-muted text-sm">Loading…</p>;
  if (isError || !data) {
    return <p className="text-text-muted text-sm">Failed to load equity.</p>;
  }

  // For paper strategies, backend populates `paper`; fall back to `live` if a legacy mock supplies it.
  const liveSeries = isLive ? data.live : [];
  const paperSeries =
    isLive ? data.paper : data.paper.length > 0 ? data.paper : data.live;
  const rows = mergeRows(liveSeries, paperSeries);

  if (rows.length === 0) {
    return (
      <Card title={isLive ? "Equity (live vs. paper twin)" : "Paper equity curve"}>
        <p className="text-text-muted text-sm">
          No snapshots yet. The equity curve appears after the first EOD run.
        </p>
      </Card>
    );
  }

  const cardTitle = isLive
    ? "Equity (live vs. paper twin)"
    : isPaperTwin
      ? "Shadow paper twin equity curve"
      : "Paper equity curve";

  return (
    <div className="space-y-4">
      {isLive && drift.data ? (
        <Card
          title="Live vs. paper twin drift (30d)"
          right={
            <Link
              to={`/strategies/${encodeURIComponent(drift.data.twin_strategy_name)}`}
              className="text-accent hover:underline"
            >
              Inspect {drift.data.twin_strategy_name} →
            </Link>
          }
        >
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="rounded-md border border-border-subtle bg-surface-raised p-3">
              <p className="text-xs text-text-muted uppercase tracking-wide">
                Signal match
              </p>
              <p
                className={`mt-1 text-lg font-semibold tabular-nums ${
                  drift.data.signal_match_pct >= 0.95
                    ? "text-positive"
                    : "text-warning"
                }`}
              >
                {formatPct(drift.data.signal_match_pct, 1)}
              </p>
              <p className="text-xs text-text-faint mt-0.5">
                Daily target-set agreement
              </p>
            </div>
            <div className="rounded-md border border-border-subtle bg-surface-raised p-3">
              <p className="text-xs text-text-muted uppercase tracking-wide">
                Max fill slippage
              </p>
              <p className="mt-1 text-lg font-semibold text-text tabular-nums">
                {drift.data.max_fill_price_diff_bps.toFixed(1)} bps
              </p>
              <p className="text-xs text-text-faint mt-0.5">
                Worst same-day fill divergence
              </p>
            </div>
            <div className="rounded-md border border-border-subtle bg-surface-raised p-3">
              <p className="text-xs text-text-muted uppercase tracking-wide">
                30-day P&amp;L gap
              </p>
              <p
                className={`mt-1 text-lg font-semibold tabular-nums ${pnlToneClass(drift.data.pnl_gap_pct)}`}
              >
                {formatSignedPct(drift.data.pnl_gap_pct, 2)}
              </p>
              <p className="text-xs text-text-faint mt-0.5">
                Live minus paper twin relative P&amp;L
              </p>
            </div>
          </div>
        </Card>
      ) : null}

      <Card title={cardTitle}>
        <div className="h-80">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart
              data={rows}
              margin={{ top: 8, right: 12, bottom: 0, left: 8 }}
            >
              <defs>
                <linearGradient id="perfLive" x1="0" y1="0" x2="0" y2="1">
                  <stop
                    offset="0%"
                    stopColor={CHART_COLORS.positive}
                    stopOpacity={0.35}
                  />
                  <stop
                    offset="100%"
                    stopColor={CHART_COLORS.positive}
                    stopOpacity={0}
                  />
                </linearGradient>
                <linearGradient id="perfPaper" x1="0" y1="0" x2="0" y2="1">
                  <stop
                    offset="0%"
                    stopColor={CHART_COLORS.muted}
                    stopOpacity={0.25}
                  />
                  <stop
                    offset="100%"
                    stopColor={CHART_COLORS.muted}
                    stopOpacity={0}
                  />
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
                formatter={(value: unknown, seriesName: unknown) => [
                  formatMoney(Number(value), currency, 2),
                  String(seriesName ?? ""),
                ]}
              />
              <Legend wrapperStyle={{ fontSize: 12, paddingTop: 8 }} />
              {isLive && liveSeries.length > 0 ? (
                <Area
                  type="monotone"
                  dataKey="live"
                  stroke={CHART_COLORS.positive}
                  fill="url(#perfLive)"
                  strokeWidth={2}
                  isAnimationActive={false}
                  name="Live"
                />
              ) : null}
              {paperSeries.length > 0 ? (
                <Area
                  type="monotone"
                  dataKey="paper"
                  stroke={isLive ? "#60a5fa" : CHART_COLORS.positive}
                  fill={isLive ? "url(#perfPaper)" : "url(#perfLive)"}
                  strokeWidth={2}
                  strokeDasharray={isLive ? "5 3" : undefined}
                  isAnimationActive={false}
                  name={isLive ? "Paper twin" : "Paper"}
                />
              ) : null}
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </Card>
    </div>
  );
}
