import { useState } from "react";
import { Badge } from "../Badge";
import { useUniverseHistory } from "../../api/hooks/useUniverse";
import { formatUtcTimestamp } from "../../lib/format";

type Props = {
  market: string;
};

export function UniverseHistoryCard({ market }: Props) {
  const [expanded, setExpanded] = useState(false);
  const { data, isLoading, isError, error } = useUniverseHistory(
    market,
    expanded,
  );

  return (
    <div className="mt-4 border border-border-subtle rounded-md">
      <button
        type="button"
        aria-expanded={expanded}
        onClick={() => setExpanded((x) => !x)}
        className="w-full text-left px-3 py-2 text-sm text-text-muted hover:text-text hover:bg-surface-raised rounded-md transition-colors"
      >
        {expanded ? "▾" : "▸"} History
      </button>
      {expanded && (
        <div className="border-t border-border-subtle p-3">
          {isLoading && <p className="text-sm text-text-muted">Loading…</p>}
          {isError && (
            <p className="text-sm text-negative">
              {(error as Error)?.message ?? "Failed to load history"}
            </p>
          )}
          {data && data.entries.length === 0 && (
            <p className="text-sm text-text-muted">No history yet.</p>
          )}
          {data && data.entries.length > 0 && (
            <div className="overflow-x-auto">
              <table className="min-w-full text-sm">
                <thead className="text-text-muted">
                  <tr>
                    <th className="text-left px-2 py-1 font-medium">
                      When (UTC)
                    </th>
                    <th className="text-left px-2 py-1 font-medium">Ticker</th>
                    <th className="text-left px-2 py-1 font-medium">Action</th>
                    <th className="text-left px-2 py-1 font-medium">By</th>
                    <th className="text-left px-2 py-1 font-medium">Reason</th>
                  </tr>
                </thead>
                <tbody>
                  {data.entries.map((e) => (
                    <tr key={e.id} className="border-t border-border-subtle">
                      <td className="px-2 py-1 text-text-muted whitespace-nowrap">
                        {formatUtcTimestamp(e.changed_at)}
                      </td>
                      <td className="px-2 py-1 text-text font-mono">
                        {e.ticker}
                      </td>
                      <td className="px-2 py-1">
                        <Badge
                          variant={e.action === "add" ? "ok" : "neutral"}
                        >
                          {e.action}
                        </Badge>
                      </td>
                      <td className="px-2 py-1 text-text-muted">
                        {e.changed_by}
                      </td>
                      <td className="px-2 py-1 text-text-muted">{e.reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
