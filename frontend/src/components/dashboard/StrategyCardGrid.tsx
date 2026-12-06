import { Link } from "react-router-dom";
import type { StrategyCard as StrategyCardData } from "../../types/dashboard";
import { Badge } from "../Badge";
import { Card } from "../Card";
import { Sparkline } from "./Sparkline";
import { formatMoney, formatPct, formatSignedMoney } from "../../lib/format";

interface StrategyCardGridProps {
  strategies: StrategyCardData[];
}

function modeBadge(mode: "live" | "paper") {
  return mode === "live" ? (
    <Badge variant="ok">live</Badge>
  ) : (
    <Badge variant="neutral">paper</Badge>
  );
}

function statusBadge(status: "enabled" | "halted" | "draft") {
  if (status === "halted") return <Badge variant="error">halted</Badge>;
  if (status === "draft") return <Badge variant="warn">draft</Badge>;
  return null;
}

export function StrategyCardGrid({ strategies }: StrategyCardGridProps) {
  if (strategies.length === 0) {
    return (
      <p className="text-text-muted text-sm">No strategies registered yet.</p>
    );
  }
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
      {strategies.map((s) => (
        <Card key={s.name}>
          <div className="flex items-center justify-between gap-2 mb-2">
            <Link
              to={`/strategies/${encodeURIComponent(s.name)}`}
              className="font-semibold text-text hover:text-accent truncate"
            >
              {s.name}
            </Link>
            <div className="flex items-center gap-1">
              {modeBadge(s.mode)}
              {statusBadge(s.status)}
            </div>
          </div>
          <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-sm">
            <dt className="text-text-faint">Market</dt>
            <dd className="text-right text-text">{s.market || "—"}</dd>
            <dt className="text-text-faint">Capital</dt>
            <dd className="text-right text-text">
              {formatMoney(s.capital_allocated, s.capital_currency)}
            </dd>
            <dt className="text-text-faint">Cash</dt>
            <dd className="text-right text-text">
              {formatMoney(s.cash, s.capital_currency)}
            </dd>
            <dt className="text-text-faint">Equity</dt>
            <dd className="text-right text-text">
              {formatMoney(s.equity, s.capital_currency)}
            </dd>
            <dt className="text-text-faint">P&amp;L today</dt>
            <dd className="text-right text-text">
              {formatSignedMoney(s.pnl_today, s.capital_currency)}
            </dd>
            <dt className="text-text-faint">P&amp;L 30d</dt>
            <dd className="text-right text-text">
              {formatSignedMoney(s.pnl_30d, s.capital_currency)}
            </dd>
            <dt className="text-text-faint">Drawdown</dt>
            <dd className="text-right text-text">{formatPct(s.drawdown)}</dd>
          </dl>
          <div className="mt-2">
            <Sparkline values={s.sparkline} />
          </div>
        </Card>
      ))}
    </div>
  );
}
