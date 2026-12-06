import { Card } from "../../Card";
import { useStrategyPositions } from "../../../api/hooks/useStrategyPositions";
import { formatMoney } from "../../../lib/format";

interface PositionsTabProps {
  name: string;
}

export function PositionsTab({ name }: PositionsTabProps) {
  const { data, isLoading, isError } = useStrategyPositions(name);
  if (isLoading) return <p className="text-text-muted text-sm">Loading…</p>;
  if (isError || !data) {
    return <p className="text-text-muted text-sm">Failed to load positions.</p>;
  }
  if (data.length === 0) {
    return (
      <Card title="Positions">
        <p className="text-text-muted text-sm">No open positions.</p>
      </Card>
    );
  }
  return (
    <Card title="Positions">
      <div className="overflow-x-auto">
        <table className="min-w-full text-sm">
          <thead className="text-text-muted">
            <tr>
              <th className="text-left px-3 py-2 font-medium">Market</th>
              <th className="text-left px-3 py-2 font-medium">Ticker</th>
              <th className="text-right px-3 py-2 font-medium">Qty</th>
              <th className="text-right px-3 py-2 font-medium">Avg cost</th>
              <th className="text-right px-3 py-2 font-medium">Last</th>
              <th className="text-right px-3 py-2 font-medium">Mkt value</th>
            </tr>
          </thead>
          <tbody>
            {data.map((p) => (
              <tr
                key={`${p.market}-${p.ticker}`}
                className="border-t border-border-subtle"
              >
                <td className="px-3 py-2 text-text-muted">{p.market}</td>
                <td className="px-3 py-2 text-text">{p.ticker}</td>
                <td className="px-3 py-2 text-right text-text">{p.qty}</td>
                <td className="px-3 py-2 text-right text-text">
                  {formatMoney(p.avg_cost, p.currency)}
                </td>
                <td className="px-3 py-2 text-right text-text">
                  {formatMoney(p.last_price, p.currency)}
                </td>
                <td className="px-3 py-2 text-right text-text">
                  {formatMoney(p.market_value, p.currency)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
