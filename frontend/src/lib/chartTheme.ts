import type { CSSProperties } from "react";

export const CHART_COLORS = {
  grid: "rgb(var(--color-border) / 0.45)",
  axis: "rgb(var(--color-text-muted))",
  positive: "rgb(var(--color-positive))",
  negative: "rgb(var(--color-negative))",
  warning: "rgb(var(--color-warning))",
  muted: "rgb(var(--color-text-muted))",
  accent: "rgb(var(--color-accent))",
} as const;

export const SERIES_PALETTE = [
  "rgb(var(--color-positive))",
  "#3b82f6",
  "#f59e0b",
  "rgb(var(--color-negative))",
  "#a855f7",
  "#06b6d4",
  "#ec4899",
  "#84cc16",
] as const;

export const CHART_TOOLTIP_STYLE: CSSProperties = {
  backgroundColor: "rgb(var(--color-surface))",
  border: "1px solid rgb(var(--color-border))",
  borderRadius: 8,
  color: "rgb(var(--color-text))",
  fontSize: 12,
};

function niceStep(value: number): number {
  const abs = Math.abs(value);
  if (abs >= 25_000) return 1_000;
  if (abs >= 5_000) return 200;
  if (abs >= 1_000) return 50;
  return 10;
}

export const PADDED_EQUITY_DOMAIN: [
  (dataMin: number) => number,
  (dataMax: number) => number,
] = [
  (dataMin: number) => {
    if (!Number.isFinite(dataMin)) return 0;
    const step = niceStep(dataMin);
    const pad = Math.max(Math.abs(dataMin) * 0.015, step);
    return Math.max(0, Math.floor((dataMin - pad) / step) * step);
  },
  (dataMax: number) => {
    if (!Number.isFinite(dataMax)) return 100;
    const step = niceStep(dataMax);
    const pad = Math.max(Math.abs(dataMax) * 0.015, step);
    return Math.ceil((dataMax + pad) / step) * step;
  },
];
