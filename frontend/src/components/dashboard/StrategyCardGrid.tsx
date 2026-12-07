import { Link } from "react-router-dom";
import type { StrategyCard as StrategyCardData } from "../../types/dashboard";
import { Badge } from "../Badge";
import { Card } from "../Card";
import { Sparkline } from "./Sparkline";
import {
  formatMoney,
  formatPct,
  formatSignedMoney,
  pnlToneClass,
} from "../../lib/format";

interface StrategyCardGridProps {
  strategies: StrategyCardData[];
  windowDays?: number;
}

function modeBadge(mode: "live" | "paper", isTwin: boolean) {
  if (isTwin) return <Badge variant="neutral">shadow twin</Badge>;
  return mode === "live" ? (
    <Badge variant="ok">live</Badge>
  ) : (
    <Badge variant="neutral">paper</Badge>
  );
}

function statusBadge(status: "enabled" | "halted" | "draft", reason?: string | null) {
  if (status === "halted") {
    return (
      <span title={reason ? `Halted: ${reason}` : "Halted"}>
        <Badge variant="error">halted</Badge>
      </span>
    );
  }
  if (status === "draft") return <Badge variant="warn">draft</Badge>;
  return null;
}

function windowShortLabel(days: number): string {
  if (days === 365) return "1y";
  return `${days}d`;
}

export function StrategyCardGrid({
  strategies,
  windowDays = 30,
}: StrategyCardGridProps) {
  if (strategies.length === 0) {
    return (
      <p className="text-text-muted text-sm">No strategies registered yet.</p>
    );
  }

  const twinsByParent = new Map<string, StrategyCardData>();
  const primary: StrategyCardData[] = [];
  for (const s of strategies) {
    const isTwin = Boolean(s.is_paper_twin) || s.name.endsWith("_paper_twin");
    if (isTwin) {
      const parentName = s.name.replace(/_paper_twin$/, "");
      twinsByParent.set(parentName, s);
    } else {
      primary.push(s);
    }
  }

  // If a twin has no matching primary card in the array, keep it visible.
  const orphanTwins = Array.from(twinsByParent.entries())
    .filter(([parentName]) => !primary.some((p) => p.name === parentName))
    .map(([, twin]) => twin);

  const visibleCards = [...primary, ...orphanTwins];
  const pnlWindowLabel = `P&L ${windowShortLabel(windowDays)}`;

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3">
      {visibleCards.map((s) => {
        const isTwin = Boolean(s.is_paper_twin) || s.name.endsWith("_paper_twin");
        const twin = twinsByParent.get(s.name);
        return (
          <Card key={s.name} className="flex flex-col justify-between">
            <div>
              <div className="flex items-start justify-between gap-2 mb-2">
                <Link
                  to={`/strategies/${encodeURIComponent(s.name)}`}
                  title={s.name}
                  className="font-semibold text-text hover:text-accent break-all text-sm leading-snug"
                >
                  {s.name}
                </Link>
                <div className="flex items-center gap-1 shrink-0">
                  {modeBadge(s.mode, isTwin)}
                  {statusBadge(s.status, s.halted_reason)}
                </div>
              </div>
              {s.status === "halted" && s.halted_reason ? (
                <p className="mb-2 text-xs text-negative truncate" title={s.halted_reason}>
                  Halted: {s.halted_reason}
                </p>
              ) : null}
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
                <dd className="text-right text-text font-medium">
                  {formatMoney(s.equity, s.capital_currency)}
                </dd>
                <dt className="text-text-faint">P&amp;L today</dt>
                <dd className={`text-right ${pnlToneClass(s.pnl_today)}`}>
                  {formatSignedMoney(s.pnl_today, s.capital_currency)}
                </dd>
                <dt className="text-text-faint">{pnlWindowLabel}</dt>
                <dd className={`text-right ${pnlToneClass(s.pnl_30d)}`}>
                  {formatSignedMoney(s.pnl_30d, s.capital_currency)}
                </dd>
                <dt className="text-text-faint">Drawdown</dt>
                <dd
                  className={`text-right ${
                    s.drawdown !== null && s.drawdown < -0.05
                      ? "text-negative"
                      : "text-text"
                  }`}
                >
                  {formatPct(s.drawdown)}
                </dd>
              </dl>
              {twin ? (
                <div className="mt-2.5 pt-2 border-t border-border-subtle flex items-center justify-between text-xs">
                  <Link
                    to={`/strategies/${encodeURIComponent(twin.name)}`}
                    title={`Open shadow paper twin (${twin.name})`}
                    className="text-text-muted hover:text-accent"
                  >
                    Paper twin →
                  </Link>
                  <span className="text-text-muted tabular-nums">
                    {formatMoney(twin.equity, twin.capital_currency)}{" "}
                    <span className={pnlToneClass(twin.pnl_today)}>
                      ({formatSignedMoney(twin.pnl_today, twin.capital_currency)})
                    </span>
                  </span>
                </div>
              ) : null}
            </div>
            <div className="mt-2">
              <Sparkline values={s.sparkline} />
            </div>
          </Card>
        );
      })}
    </div>
  );
}
