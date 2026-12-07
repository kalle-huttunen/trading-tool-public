import { useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Button } from "../Button";
import { Card } from "../Card";
import { Modal } from "../Modal";
import { useBacktestDetail } from "../../api/hooks/useBacktests";
import {
  CHART_COLORS,
  CHART_TOOLTIP_STYLE,
  PADDED_EQUITY_DOMAIN,
} from "../../lib/chartTheme";
import {
  formatCompactMoney,
  formatCriterionName,
  formatMoney,
  formatPct,
  formatPrice,
  formatQty,
  formatSignedMoney,
  formatSignedPct,
  pnlToneClass,
} from "../../lib/format";

interface BacktestDetailModalProps {
  runId: number | null;
  onClose: () => void;
  currency?: string;
}

interface ChartRow {
  asof: string;
  equity: number;
}

function formatSummaryMetric(key: string, val: unknown, currency: string): string {
  if (val === null || val === undefined) return "—";
  const num = typeof val === "number" ? val : Number(val);
  const lk = key.toLowerCase();
  if (Number.isFinite(num)) {
    if (
      lk.includes("return") ||
      lk.includes("drawdown") ||
      lk.includes("cagr") ||
      lk.includes("win_rate") ||
      lk.includes("pct")
    ) {
      return lk.includes("return") || lk.includes("cagr")
        ? formatSignedPct(num, 2)
        : formatPct(num, 2);
    }
    if (lk.includes("equity") || lk.includes("pnl") || lk.includes("capital")) {
      return lk.includes("pnl")
        ? formatSignedMoney(num, currency, 2)
        : formatPrice(num, currency);
    }
    if (lk.includes("sharpe") || lk.includes("sortino") || lk.includes("calmar")) {
      return num.toFixed(2);
    }
    if (Number.isInteger(num)) {
      return String(num);
    }
    return num.toFixed(2);
  }
  return String(val);
}

export function BacktestDetailModal({
  runId,
  onClose,
  currency = "USD",
}: BacktestDetailModalProps) {
  const { data, isLoading, isError, error } = useBacktestDetail(runId);
  const [showAllTrades, setShowAllTrades] = useState(false);

  const title = data
    ? `Backtest #${data.id} · ${data.strategy_name}`
    : runId !== null
      ? `Backtest #${runId}`
      : "";

  const trades = data?.summary.trades ?? [];
  const visibleTrades = showAllTrades ? trades : trades.slice(0, 100);

  return (
    <Modal
      open={runId !== null}
      onClose={() => {
        setShowAllTrades(false);
        onClose();
      }}
      size="xl"
      title={title}
      footer={
        <Button
          variant="secondary"
          onClick={() => {
            setShowAllTrades(false);
            onClose();
          }}
        >
          Close
        </Button>
      }
    >
      <div className="space-y-4">
        {isLoading ? (
          <p className="text-text-muted text-sm">Loading…</p>
        ) : isError || !data ? (
          <p className="text-negative text-sm">
            {(error as Error)?.message ?? "Failed to load"}
          </p>
        ) : (
          <>
            <Card
              title="Summary metrics"
              right={`${data.start_date} → ${data.end_date}`}
            >
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                {Object.entries(data.summary.summary ?? {}).map(([k, v]) => (
                  <div
                    key={k}
                    className="rounded-md border border-border-subtle bg-surface-raised p-2.5"
                  >
                    <p className="text-xs text-text-muted">
                      {formatCriterionName(k)}
                    </p>
                    <p className="mt-1 text-sm font-semibold text-text tabular-nums">
                      {formatSummaryMetric(k, v, currency)}
                    </p>
                  </div>
                ))}
              </div>
            </Card>

            <Card title="Equity curve">
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart
                    data={data.equity_curve.points.map(
                      (p): ChartRow => ({
                        asof: p.asof,
                        equity: Number(p.equity),
                      }),
                    )}
                    margin={{ top: 8, right: 12, bottom: 0, left: 8 }}
                  >
                    <defs>
                      <linearGradient id="btG" x1="0" y1="0" x2="0" y2="1">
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
                    </defs>
                    <CartesianGrid
                      stroke={CHART_COLORS.grid}
                      strokeDasharray="3 3"
                    />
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
                      tickFormatter={(v: number) =>
                        formatCompactMoney(v, currency)
                      }
                    />
                    <Tooltip
                      contentStyle={CHART_TOOLTIP_STYLE}
                      formatter={(val: unknown) => [
                        formatMoney(Number(val), currency, 2),
                        "Equity",
                      ]}
                    />
                    <Area
                      type="monotone"
                      dataKey="equity"
                      stroke={CHART_COLORS.positive}
                      fill="url(#btG)"
                      strokeWidth={2}
                      isAnimationActive={false}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card title="By-year breakdown">
              {(() => {
                const rows = Object.entries(data.summary.by_year ?? {}).map(
                  ([year, m]) => ({
                    year,
                    total_return:
                      m && typeof m === "object" && "total_return" in m
                        ? Number(
                            (m as Record<string, string | number>)[
                              "total_return"
                            ],
                          )
                        : 0,
                  }),
                );
                if (rows.length === 0) {
                  return (
                    <p className="text-text-muted text-sm">
                      No yearly breakdown available.
                    </p>
                  );
                }
                return (
                  <div className="h-48">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={rows}
                        margin={{ top: 8, right: 12, bottom: 0, left: 8 }}
                      >
                        <CartesianGrid
                          stroke={CHART_COLORS.grid}
                          strokeDasharray="3 3"
                        />
                        <XAxis
                          dataKey="year"
                          stroke={CHART_COLORS.axis}
                          fontSize={12}
                        />
                        <YAxis
                          stroke={CHART_COLORS.axis}
                          fontSize={12}
                          width={56}
                          tickFormatter={(v: number) => formatPct(v, 0)}
                        />
                        <Tooltip
                          contentStyle={CHART_TOOLTIP_STYLE}
                          formatter={(val: unknown) => [
                            formatSignedPct(Number(val), 2),
                            "Return",
                          ]}
                        />
                        <Bar dataKey="total_return" isAnimationActive={false}>
                          {rows.map((entry) => (
                            <Cell
                              key={entry.year}
                              fill={
                                entry.total_return >= 0
                                  ? CHART_COLORS.positive
                                  : CHART_COLORS.negative
                              }
                            />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                );
              })()}
            </Card>

            <Card
              title={`Trades (${trades.length})`}
              right={
                trades.length > 100 ? (
                  <button
                    type="button"
                    onClick={() => setShowAllTrades((v) => !v)}
                    className="text-accent hover:underline"
                  >
                    {showAllTrades
                      ? "Show first 100"
                      : `Show all ${trades.length} trades`}
                  </button>
                ) : null
              }
            >
              {trades.length === 0 ? (
                <p className="text-text-muted text-sm">No closed trades.</p>
              ) : (
                <div className="overflow-x-auto max-h-60">
                  <table className="min-w-full text-xs">
                    <thead className="text-text-muted">
                      <tr>
                        <th className="text-left px-2 py-1">Ticker</th>
                        <th className="text-left px-2 py-1">Entry</th>
                        <th className="text-left px-2 py-1">Exit</th>
                        <th className="text-right px-2 py-1">Qty</th>
                        <th className="text-right px-2 py-1">P&amp;L</th>
                      </tr>
                    </thead>
                    <tbody>
                      {visibleTrades.map((t, idx) => (
                        <tr
                          key={idx}
                          className="border-t border-border-subtle"
                        >
                          <td className="px-2 py-1 text-text font-mono">
                            {t.ticker}
                          </td>
                          <td className="px-2 py-1 text-text-muted">
                            {t.entry_date}
                          </td>
                          <td className="px-2 py-1 text-text-muted">
                            {t.exit_date}
                          </td>
                          <td className="px-2 py-1 text-right text-text">
                            {formatQty(t.qty)}
                          </td>
                          <td
                            className={`px-2 py-1 text-right font-medium ${pnlToneClass(t.pnl)}`}
                          >
                            {formatSignedMoney(t.pnl, currency, 2)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </>
        )}
      </div>
    </Modal>
  );
}
