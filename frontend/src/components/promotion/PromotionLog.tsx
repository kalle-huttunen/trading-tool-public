import type { PromotionLogEntry } from "../../types/promotion";
import { Card } from "../Card";
import { formatMoney } from "../../lib/format";

interface PromotionLogProps {
  entries: PromotionLogEntry[];
}

function formatAt(at: string): string {
  return new Date(at).toISOString().replace("T", " ").slice(0, 16);
}

export function PromotionLog({ entries }: PromotionLogProps) {
  if (entries.length === 0) {
    return (
      <Card title="Recent promotions">
        <p className="text-text-muted text-sm">No promotions yet.</p>
      </Card>
    );
  }
  return (
    <Card title="Recent promotions">
      <div className="overflow-x-auto">
        <table className="min-w-full text-sm">
          <thead className="text-text-muted">
            <tr>
              <th className="text-left px-3 py-2 font-medium">When</th>
              <th className="text-left px-3 py-2 font-medium">Strategy</th>
              <th className="text-left px-3 py-2 font-medium">From → To</th>
              <th className="text-right px-3 py-2 font-medium">Capital</th>
              <th className="text-left px-3 py-2 font-medium">By</th>
            </tr>
          </thead>
          <tbody>
            {entries.map((e) => (
              <tr key={e.id} className="border-t border-border-subtle">
                <td className="px-3 py-2 text-text-muted">{formatAt(e.at)}</td>
                <td className="px-3 py-2 text-text">{e.strategy_name}</td>
                <td className="px-3 py-2 text-text-muted">
                  {e.from_mode} → {e.to_mode}
                </td>
                <td className="px-3 py-2 text-right text-text">
                  {formatMoney(e.capital, e.capital_currency)}
                </td>
                <td className="px-3 py-2 text-text-muted">{e.performed_by}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
