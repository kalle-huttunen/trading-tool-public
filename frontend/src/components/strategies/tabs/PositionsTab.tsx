import { Card } from "../../Card";
import { useStrategyPositions } from "../../../api/hooks/useStrategyPositions";
import {
  formatPct,
  formatPrice,
  formatQty,
  formatSignedMoney,
  formatSignedPct,
  pnlToneClass,
} from "../../../lib/format";

interface PositionsTabProps {
  name: string;
  cashBalance?: string | null;
  currency?: string;
}

export function PositionsTab({
  name,
  cashBalance = null,
  currency = "USD",
}: PositionsTabProps) {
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

  const totalInvested = data.reduce(
    (sum, p) => sum + (p.market_value !== null ? Number(p.market_value) : 0),
    0,
  );
  const cashNum = cashBalance !== null ? Number(cashBalance) : null;
  const totalPortfolio =
    cashNum !== null && Number.isFinite(cashNum)
      ? totalInvested + cashNum
      : totalInvested;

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
              <th className="text-right px-3 py-2 font-medium">
                Unrealized P&amp;L
              </th>
              <th className="text-right px-3 py-2 font-medium">Weight</th>
            </tr>
          </thead>
          <tbody>
            {data.map((p) => {
              const qty = Number(p.qty);
              const avg = Number(p.avg_cost);
              const costBasis = qty * avg;
              const mktVal =
                p.market_value !== null
                  ? Number(p.market_value)
                  : p.last_price !== null
                    ? qty * Number(p.last_price)
                    : null;
              const unrealized =
                mktVal !== null && Number.isFinite(costBasis)
                  ? mktVal - costBasis
                  : null;
              const unrealizedPct =
                unrealized !== null && costBasis > 0
                  ? unrealized / costBasis
                  : null;
              const weight =
                mktVal !== null && totalPortfolio > 0
                  ? mktVal / totalPortfolio
                  : null;

              return (
                <tr
                  key={`${p.market}-${p.ticker}`}
                  className="border-t border-border-subtle"
                >
                  <td className="px-3 py-2 text-text-muted">{p.market}</td>
                  <td className="px-3 py-2 text-text font-mono font-medium">
                    {p.ticker}
                  </td>
                  <td className="px-3 py-2 text-right text-text">
                    {formatQty(p.qty)}
                  </td>
                  <td className="px-3 py-2 text-right text-text">
                    {formatPrice(p.avg_cost, p.currency)}
                  </td>
                  <td className="px-3 py-2 text-right text-text">
                    {formatPrice(p.last_price, p.currency)}
                  </td>
                  <td className="px-3 py-2 text-right text-text font-medium">
                    {formatPrice(mktVal, p.currency)}
                  </td>
                  <td
                    className={`px-3 py-2 text-right ${pnlToneClass(unrealized)}`}
                  >
                    {unrealized !== null ? (
                      <>
                        {formatSignedMoney(unrealized, p.currency, 2)}
                        {unrealizedPct !== null
                          ? ` (${formatSignedPct(unrealizedPct, 1)})`
                          : ""}
                      </>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="px-3 py-2 text-right text-text-muted">
                    {formatPct(weight)}
                  </td>
                </tr>
              );
            })}
          </tbody>
          {cashNum !== null && Number.isFinite(cashNum) ? (
            <tfoot className="border-t-2 border-border-subtle text-xs text-text-muted">
              <tr>
                <td colSpan={5} className="px-3 py-2">
                  Invested: {formatPrice(totalInvested, currency)} · Cash:{" "}
                  {formatPrice(cashNum, currency)}
                </td>
                <td className="px-3 py-2 text-right font-semibold text-text">
                  {formatPrice(totalPortfolio, currency)}
                </td>
                <td className="px-3 py-2 text-right">Total equity</td>
                <td className="px-3 py-2 text-right">100.0%</td>
              </tr>
            </tfoot>
          ) : null}
        </table>
      </div>
    </Card>
  );
}
