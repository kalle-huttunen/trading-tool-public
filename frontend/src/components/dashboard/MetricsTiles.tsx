import { Card } from "../Card";
import type { DashboardTotals } from "../../types/dashboard";
import { formatMoney, formatPct, formatSignedMoney } from "../../lib/format";

interface MetricsTilesProps {
  totals: DashboardTotals;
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
  if (!Number.isFinite(n) || n === 0) return "neutral";
  return n > 0 ? "positive" : "negative";
}

const TONE_CLASSES: Record<Tone, string> = {
  positive: "text-positive",
  negative: "text-negative",
  neutral: "text-text",
};

export function MetricsTiles({ totals }: MetricsTilesProps) {
  const tiles: Tile[] = [
    {
      label: "Total equity",
      value: formatMoney(totals.total_equity),
      hint: `Live ${formatMoney(totals.total_equity_live)} · Paper ${formatMoney(totals.total_equity_paper)}`,
    },
    {
      label: "Total cash",
      value: formatMoney(totals.total_cash),
      hint: `Live ${formatMoney(totals.total_cash_live)} · Paper ${formatMoney(totals.total_cash_paper)}`,
    },
    {
      label: "Today's P&L (live)",
      value: formatSignedMoney(totals.pnl_today_live),
      tone: classifyPnl(totals.pnl_today_live),
    },
    {
      label: "30-day P&L",
      value: formatSignedMoney(totals.pnl_30d),
      tone: classifyPnl(totals.pnl_30d),
    },
    {
      label: "Max drawdown (30d)",
      value: formatPct(totals.max_drawdown_30d),
      tone: totals.max_drawdown_30d < -0.05 ? "negative" : "neutral",
    },
  ];

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
      {tiles.map((tile) => (
        <Card key={tile.label}>
          <p className="text-text-muted text-xs uppercase tracking-wide">{tile.label}</p>
          <p
            className={`mt-2 text-2xl font-semibold ${TONE_CLASSES[tile.tone ?? "neutral"]}`}
          >
            {tile.value}
          </p>
          {tile.hint ? <p className="mt-1 text-xs text-text-faint">{tile.hint}</p> : null}
        </Card>
      ))}
    </div>
  );
}
