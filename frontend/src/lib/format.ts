const NBSP = " ";

export function formatMoney(value: string | number | null, currency = "EUR"): string {
  if (value === null || value === undefined) return `${currency}${NBSP}—`;
  const n = typeof value === "string" ? Number(value) : value;
  if (!Number.isFinite(n)) return `${currency}${NBSP}—`;
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency,
    maximumFractionDigits: 0,
  }).format(n);
}

export function formatSignedMoney(
  value: string | number | null,
  currency = "EUR",
): string {
  const txt = formatMoney(value, currency);
  if (value === null || value === undefined) return txt;
  const n = typeof value === "string" ? Number(value) : value;
  if (!Number.isFinite(n) || n === 0) return txt;
  return n > 0 ? `+${txt}` : txt;
}

export function formatPct(value: number | null, fractionDigits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return `${(value * 100).toFixed(fractionDigits)}%`;
}
