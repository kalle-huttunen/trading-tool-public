const NBSP = "\u00A0";

export function formatMoney(
  value: string | number | null | undefined,
  currency = "EUR",
  fractionDigits = 0,
): string {
  if (value === null || value === undefined) return `${currency}${NBSP}—`;
  const n = typeof value === "string" ? Number(value) : value;
  if (!Number.isFinite(n)) return `${currency}${NBSP}—`;
  const factor = 10 ** fractionDigits;
  const rounded = Object.is(Math.round(n * factor) / factor, -0)
    ? 0
    : Math.round(n * factor) / factor;
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency,
    minimumFractionDigits: fractionDigits,
    maximumFractionDigits: fractionDigits,
  }).format(rounded);
}

export function formatPrice(
  value: string | number | null | undefined,
  currency = "USD",
): string {
  return formatMoney(value, currency, 2);
}

export function formatSignedMoney(
  value: string | number | null | undefined,
  currency = "EUR",
  fractionDigits = 0,
): string {
  if (value === null || value === undefined) return formatMoney(null, currency, fractionDigits);
  const n = typeof value === "string" ? Number(value) : value;
  if (!Number.isFinite(n)) return formatMoney(null, currency, fractionDigits);
  const factor = 10 ** fractionDigits;
  const rounded = Math.round(n * factor) / factor;
  if (rounded === 0) return formatMoney(0, currency, fractionDigits);
  const txt = formatMoney(rounded, currency, fractionDigits);
  return rounded > 0 ? `+${txt}` : txt;
}

export function formatCompactMoney(
  value: number,
  currency = "USD",
): string {
  if (!Number.isFinite(value)) return "";
  const abs = Math.abs(value);
  if (abs >= 1_000_000) {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency,
      notation: "compact",
      maximumFractionDigits: 2,
    }).format(value);
  }
  if (abs >= 1_000) {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency,
      notation: "compact",
      maximumFractionDigits: 1,
    }).format(value);
  }
  return formatMoney(value, currency, 0);
}

export function formatQty(value: string | number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  const n = typeof value === "string" ? Number(value) : value;
  if (!Number.isFinite(n)) return "—";
  return new Intl.NumberFormat("en-US", {
    minimumFractionDigits: 0,
    maximumFractionDigits: 4,
  }).format(n);
}

export function formatPct(value: number | null | undefined, fractionDigits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return `${(value * 100).toFixed(fractionDigits)}%`;
}

export function formatSignedPct(
  value: number | null | undefined,
  fractionDigits = 1,
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  const pct = value * 100;
  const factor = 10 ** fractionDigits;
  const rounded = Math.round(pct * factor) / factor;
  if (rounded === 0) return `${(0).toFixed(fractionDigits)}%`;
  const sign = rounded > 0 ? "+" : "";
  return `${sign}${rounded.toFixed(fractionDigits)}%`;
}

export function pnlToneClass(value: string | number | null | undefined): string {
  if (value === null || value === undefined) return "text-text";
  const n = typeof value === "string" ? Number(value) : value;
  if (!Number.isFinite(n) || n === 0) return "text-text";
  return n > 0 ? "text-positive" : "text-negative";
}

export function formatUtcTimestamp(iso: string | null | undefined): string {
  if (!iso) return "never";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return `${d.toISOString().slice(0, 16).replace("T", " ")} UTC`;
}

const CRITERION_LABELS: Record<string, string> = {
  min_paper_days: "Minimum paper trading days",
  min_trades: "Minimum paper trades",
  min_sharpe: "Minimum Sharpe ratio",
  max_drawdown: "Maximum drawdown cap",
  min_signal_match: "Backtest signal match",
  max_paper_vs_backtest_pnl_drift: "Paper vs. backtest P&L drift cap",
};

export function formatCriterionName(name: string): string {
  if (CRITERION_LABELS[name]) return CRITERION_LABELS[name];
  return name
    .replace(/_/g, " ")
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export function formatCriterionValue(
  criterionName: string,
  value: number | null | undefined,
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  if (criterionName === "min_paper_days") {
    const days = Math.round(value);
    return `${days} ${days === 1 ? "day" : "days"}`;
  }
  if (criterionName === "min_trades" || criterionName.endsWith("_count")) {
    return `${Math.round(value)}`;
  }
  if (
    criterionName.includes("drawdown") ||
    criterionName.includes("match") ||
    criterionName.includes("drift") ||
    criterionName.includes("pct")
  ) {
    return formatPct(Math.abs(value), 1);
  }
  if (criterionName.includes("sharpe")) {
    return value.toFixed(2);
  }
  return Number.isInteger(value) ? String(value) : value.toFixed(2);
}
