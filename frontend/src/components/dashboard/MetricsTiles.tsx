import { Card } from "../Card";
import type { DashboardTotals } from "../../types/dashboard";
import { formatMoney, formatPct, formatSignedMoney } from "../../lib/format";

interface MetricsTilesProps {
  totals: DashboardTotals;
  currency?: string;
  windowDays?: number;
}

type Tone = "positive" | "negative" | "neutral";

interface Tile {
  label: string;
  value: string;
  hint?: string;
  tone?: Tone;
}

function classifyPnl(v: string): Tone {
  const n = Number(v);
  if (!Number.isFinite(n) || Math.round(n) === 0) return "neutral";
  return n > 0 ? "positive" : "negative";
}

function windowPnlLabel(days: number): string {
  if (days === 365) return "1-year P&L";
  return `${days}-day P&L`;
}

function windowDdLabel(days: number): string {
  if (days === 365) return "Max drawdown (1y)";
  return `Max drawdown (${days}d)`;
}

const TONE_CLASSES: Record<Tone, string> = {
  positive: "text-positive",
  negative: "text-negative",
  neutral: "text-text",
};

export function MetricsTiles({
  totals,
  currency = "EUR",
  windowDays = 30,
}: MetricsTilesProps) {
  const tiles: Tile[] = [
    {
      label: "Total equity",
      value: formatMoney(totals.total_equity, currency),
      hint: `Live ${formatMoney(totals.total_equity_live, currency)} · Paper ${formatMoney(totals.total_equity_paper, currency)}`,
    },
    {
      label: "Total cash",
      value: formatMoney(totals.total_cash, currency),
      hint: `Live ${formatMoney(totals.total_cash_live, currency)} · Paper ${formatMoney(totals.total_cash_paper, currency)}`,
    },
    {
      label: "Today's P&L (live)",
      value: formatSignedMoney(totals.pnl_today_live, currency),
      tone: classifyPnl(totals.pnl_today_live),
      hint: "Real-money live strategies",
    },
    {
      label: windowPnlLabel(windowDays),
      value: formatSignedMoney(totals.pnl_30d, currency),
      tone: classifyPnl(totals.pnl_30d),
      hint: "Live + primary paper strategies",
    },
    {
      label: windowDdLabel(windowDays),
      value: formatPct(totals.max_drawdown_30d),
      tone: totals.max_drawdown_30d < -0.05 ? "negative" : "neutral",
      hint: "Peak-to-trough over selected window",
    },
  ];

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
      {tiles.map((tile) => (
        <Card key={tile.label}>
          <p className="text-text-muted text-xs uppercase tracking-wide">
            {tile.label}
          </p>
          <p
            className={`mt-2 text-2xl font-semibold tabular-nums ${TONE_CLASSES[tile.tone ?? "neutral"]}`}
          >
            {tile.value}
          </p>
          {tile.hint ? (
            <p className="mt-1 text-xs text-text-faint">{tile.hint}</p>
          ) : null}
        </Card>
      ))}
    </div>
  );
}
