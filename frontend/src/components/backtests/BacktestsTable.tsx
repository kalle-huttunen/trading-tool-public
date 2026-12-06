import type { BacktestRunSummary } from "../../types/backtests";
import { formatPct } from "../../lib/format";

interface BacktestsTableProps {
  runs: BacktestRunSummary[];
  selected: Set<number>;
  onToggleSelect: (id: number) => void;
  onOpenDetail: (id: number) => void;
}

function formatSharpe(v: number | null): string {
  if (v === null || !Number.isFinite(v)) return "—";
  return v.toFixed(2);
}

function formatAt(at: string): string {
  return new Date(at).toISOString().replace("T", " ").slice(0, 16);
}

export function BacktestsTable({
  runs,
  selected,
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
            <th className="px-3 py-2"></th>
            <th className="text-left px-3 py-2 font-medium">ID</th>
            <th className="text-left px-3 py-2 font-medium">Strategy</th>
            <th className="text-left px-3 py-2 font-medium">Range</th>
            <th className="text-right px-3 py-2 font-medium">Total return</th>
            <th className="text-right px-3 py-2 font-medium">Sharpe</th>
            <th className="text-right px-3 py-2 font-medium">Max DD</th>
            <th className="text-left px-3 py-2 font-medium">Run at</th>
          </tr>
        </thead>
        <tbody>
          {runs.map((r) => (
            <tr
              key={r.id}
              className="border-t border-border-subtle hover:bg-surface-raised/40 cursor-pointer"
            >
              <td className="px-3 py-2">
                <input
                  type="checkbox"
                  checked={selected.has(r.id)}
                  onChange={() => onToggleSelect(r.id)}
                  onClick={(e) => e.stopPropagation()}
                  aria-label={`Select backtest ${r.id}`}
                />
              </td>
              <td
                className="px-3 py-2 text-text-muted"
                onClick={() => onOpenDetail(r.id)}
              >
                {r.id}
              </td>
              <td
                className="px-3 py-2 text-text font-medium"
                onClick={() => onOpenDetail(r.id)}
              >
                {r.strategy_name}
              </td>
              <td
                className="px-3 py-2 text-text-muted"
                onClick={() => onOpenDetail(r.id)}
              >
                {r.start_date} → {r.end_date}
              </td>
              <td
                className="px-3 py-2 text-right text-text"
                onClick={() => onOpenDetail(r.id)}
              >
                {formatPct(r.total_return)}
              </td>
              <td
                className="px-3 py-2 text-right text-text"
                onClick={() => onOpenDetail(r.id)}
              >
                {formatSharpe(r.sharpe)}
              </td>
              <td
                className="px-3 py-2 text-right text-text"
                onClick={() => onOpenDetail(r.id)}
              >
                {formatPct(r.max_drawdown)}
              </td>
              <td
                className="px-3 py-2 text-text-muted"
                onClick={() => onOpenDetail(r.id)}
              >
                {formatAt(r.run_at)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
