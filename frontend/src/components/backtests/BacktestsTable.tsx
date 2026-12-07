import type { BacktestRunSummary } from "../../types/backtests";
import {
  formatPct,
  formatSignedPct,
  formatUtcTimestamp,
  pnlToneClass,
} from "../../lib/format";

interface BacktestsTableProps {
  runs: BacktestRunSummary[];
  selected: Set<number>;
  colorByRunId?: Map<number, string>;
  onToggleSelect: (id: number) => void;
  onOpenDetail: (id: number) => void;
}

function formatSharpe(v: number | null): string {
  if (v === null || !Number.isFinite(v)) return "—";
  return v.toFixed(2);
}

export function BacktestsTable({
  runs,
  selected,
  colorByRunId,
  onToggleSelect,
  onOpenDetail,
}: BacktestsTableProps) {
  if (runs.length === 0) {
    return <p className="text-text-muted text-sm">No backtest runs yet.</p>;
  }
  return (
    <div className="overflow-x-auto rounded-md border border-border-subtle">
      <table className="min-w-full text-sm">
        <thead className="bg-surface-raised text-text-muted">
          <tr>
            <th className="px-3 py-2 text-left font-medium w-16">Compare</th>
            <th className="text-left px-3 py-2 font-medium">ID</th>
            <th className="text-left px-3 py-2 font-medium">Strategy</th>
            <th className="text-left px-3 py-2 font-medium">Range</th>
            <th className="text-right px-3 py-2 font-medium">Total return</th>
            <th className="text-right px-3 py-2 font-medium">Sharpe</th>
            <th className="text-right px-3 py-2 font-medium">Max DD</th>
            <th className="text-left px-3 py-2 font-medium">Run at (UTC)</th>
            <th className="text-right px-3 py-2 font-medium">Report</th>
          </tr>
        </thead>
        <tbody>
          {runs.map((r) => {
            const swatch = colorByRunId?.get(r.id);
            return (
              <tr
                key={r.id}
                onClick={() => onOpenDetail(r.id)}
                className="border-t border-border-subtle hover:bg-surface-raised/40 cursor-pointer"
              >
                <td
                  className="px-3 py-2"
                  onClick={(e) => e.stopPropagation()}
                >
                  <label className="inline-flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={selected.has(r.id)}
                      onChange={() => onToggleSelect(r.id)}
                      aria-label={`Select backtest ${r.id}`}
                    />
                    {swatch ? (
                      <span
                        aria-hidden="true"
                        className="inline-block h-2.5 w-2.5 rounded-full"
                        style={{ backgroundColor: swatch }}
                      />
                    ) : null}
                  </label>
                </td>
                <td className="px-3 py-2 text-text-muted">#{r.id}</td>
                <td className="px-3 py-2 text-text font-medium">
                  {r.strategy_name}
                </td>
                <td className="px-3 py-2 text-text-muted whitespace-nowrap">
                  {r.start_date} → {r.end_date}
                </td>
                <td
                  className={`px-3 py-2 text-right font-medium ${pnlToneClass(r.total_return)}`}
                >
                  {formatSignedPct(r.total_return)}
                </td>
                <td className="px-3 py-2 text-right text-text">
                  {formatSharpe(r.sharpe)}
                </td>
                <td
                  className={`px-3 py-2 text-right ${
                    r.max_drawdown !== null && r.max_drawdown < -0.1
                      ? "text-negative"
                      : "text-text"
                  }`}
                >
                  {formatPct(r.max_drawdown)}
                </td>
                <td className="px-3 py-2 text-text-muted whitespace-nowrap">
                  {formatUtcTimestamp(r.run_at)}
                </td>
                <td
                  className="px-3 py-2 text-right"
                  onClick={(e) => e.stopPropagation()}
                >
                  <button
                    type="button"
                    onClick={() => onOpenDetail(r.id)}
                    className="text-xs text-accent hover:underline font-medium"
                  >
                    Details →
                  </button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
