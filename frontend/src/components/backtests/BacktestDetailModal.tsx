import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Card } from "../Card";
import { Modal } from "../Modal";
import { useBacktestDetail } from "../../api/hooks/useBacktests";

interface BacktestDetailModalProps {
  runId: number | null;
  onClose: () => void;
}

interface ChartRow {
  asof: string;
  equity: number;
}

export function BacktestDetailModal({
  runId,
  onClose,
}: BacktestDetailModalProps) {
  const { data, isLoading, isError, error } = useBacktestDetail(runId);
  return (
    <Modal
      open={runId !== null}
      onClose={onClose}
      title={runId !== null ? `Backtest ${runId}` : ""}
    >
      <div className="space-y-3 max-h-[70vh] overflow-y-auto -mr-1 pr-1">
        {isLoading ? (
          <p className="text-text-muted text-sm">Loading…</p>
        ) : isError || !data ? (
          <p className="text-text-muted text-sm">
            {(error as Error)?.message ?? "Failed to load"}
          </p>
        ) : (
          <>
            <Card title="Summary">
              <pre className="text-xs text-text-muted whitespace-pre overflow-x-auto">
                {JSON.stringify(data.summary.summary, null, 2)}
              </pre>
            </Card>
            <Card title="Equity curve">
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart
                    data={data.equity_curve.points.map(
                      (p): ChartRow => ({
                        asof: p.asof,
                        equity: Number(p.equity),
                      }),
                    )}
                    margin={{ top: 8, right: 8, bottom: 0, left: 0 }}
                  >
                    <defs>
                      <linearGradient id="btG" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor="rgb(52 211 153)" stopOpacity={0.4} />
                        <stop offset="100%" stopColor="rgb(52 211 153)" stopOpacity={0} />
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
                      dataKey="equity"
                      stroke="rgb(52 211 153)"
                      fill="url(#btG)"
                      strokeWidth={2}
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
                        ? Number((m as Record<string, string | number>)["total_return"])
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
                      <BarChart data={rows}>
                        <CartesianGrid stroke="rgb(51 65 85)" strokeDasharray="3 3" />
                        <XAxis dataKey="year" stroke="rgb(148 163 184)" fontSize={12} />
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
                        <Bar dataKey="total_return" fill="rgb(52 211 153)" />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                );
              })()}
            </Card>
            <Card title={`Trades (${data.summary.trades.length})`}>
              <div className="overflow-x-auto max-h-48">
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
                    {data.summary.trades.slice(0, 100).map((t, idx) => (
                      <tr key={idx} className="border-t border-border-subtle">
                        <td className="px-2 py-1 text-text">{t.ticker}</td>
                        <td className="px-2 py-1 text-text-muted">{t.entry_date}</td>
                        <td className="px-2 py-1 text-text-muted">{t.exit_date}</td>
                        <td className="px-2 py-1 text-right text-text">{t.qty}</td>
                        <td className="px-2 py-1 text-right text-text">{t.pnl}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </>
        )}
      </div>
    </Modal>
  );
}
