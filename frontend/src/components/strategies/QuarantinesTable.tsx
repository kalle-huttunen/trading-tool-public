import { Badge } from "../Badge";
import { Card } from "../Card";
import type { TickerQuarantine } from "../../types/quarantines";
import { formatUtcTimestamp } from "../../lib/format";

type Props = {
  items: TickerQuarantine[];
};

export function QuarantinesTable({ items }: Props) {
  if (items.length === 0) {
    return (
      <Card title="Active Quarantines">
        <p className="text-text-muted text-sm">No active quarantines.</p>
      </Card>
    );
  }
  return (
    <Card title="Active Quarantines">
      <div className="overflow-x-auto">
        <table className="min-w-full text-sm">
          <thead className="text-text-muted">
            <tr>
              <th className="text-left px-3 py-2 font-medium">Ticker</th>
              <th className="text-left px-3 py-2 font-medium">Started (UTC)</th>
              <th className="text-left px-3 py-2 font-medium">Expires (UTC)</th>
              <th className="text-left px-3 py-2 font-medium">Source</th>
              <th className="text-left px-3 py-2 font-medium">Reason</th>
            </tr>
          </thead>
          <tbody>
            {items.map((q) => (
              <tr key={q.id} className="border-t border-border-subtle">
                <td className="px-3 py-2 font-mono font-medium text-text">
                  {q.ticker}
                </td>
                <td className="px-3 py-2 text-text whitespace-nowrap">
                  {formatUtcTimestamp(q.started_at)}
                </td>
                <td className="px-3 py-2 text-text whitespace-nowrap">
                  {formatUtcTimestamp(q.expires_at)}
                </td>
                <td className="px-3 py-2">
                  <Badge variant="warn">{q.source}</Badge>
                </td>
                <td className="px-3 py-2 text-text-muted">{q.reason}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
