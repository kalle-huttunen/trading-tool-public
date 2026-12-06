import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import type { StrategyListItem } from "../../types/strategies";
import { Badge } from "../Badge";
import { Button } from "../Button";
import { formatMoney, formatPct, formatSignedMoney } from "../../lib/format";
import {
  useHaltStrategy,
  useUnhaltStrategy,
} from "../../api/hooks/useStrategyMutations";

type SortKey =
  | "name"
  | "mode"
  | "status"
  | "equity"
  | "pnl_today"
  | "pnl_all_time"
  | "sharpe"
  | "max_drawdown"
  | "last_signal_at";

interface StrategiesTableProps {
  strategies: StrategyListItem[];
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
  return <Badge variant="neutral">enabled</Badge>;
}

function formatSharpe(v: number | null): string {
  if (v === null || !Number.isFinite(v)) return "—";
  return v.toFixed(2);
}

function formatLastSignal(at: string | null): string {
  if (!at) return "never";
  return new Date(at).toISOString().replace("T", " ").slice(0, 16);
}

function cmp(a: string | number | null, b: string | number | null): number {
  if (a === null && b === null) return 0;
  if (a === null) return -1;
  if (b === null) return 1;
  if (typeof a === "number" && typeof b === "number") return a - b;
  return String(a).localeCompare(String(b));
}

function sortKeyValue(s: StrategyListItem, key: SortKey): string | number | null {
  switch (key) {
    case "name":
      return s.name;
    case "mode":
      return s.mode;
    case "status":
      return s.status;
    case "equity":
      return s.equity ? Number(s.equity) : null;
    case "pnl_today":
      return s.pnl_today ? Number(s.pnl_today) : null;
    case "pnl_all_time":
      return s.pnl_all_time ? Number(s.pnl_all_time) : null;
    case "sharpe":
      return s.sharpe;
    case "max_drawdown":
      return s.max_drawdown;
    case "last_signal_at":
      return s.last_signal_at;
  }
}

function InlineHaltButton({ s }: { s: StrategyListItem }) {
  const halt = useHaltStrategy(s.name);
  const unhalt = useUnhaltStrategy(s.name);
  if (s.status === "halted") {
    return (
      <Button
        variant="secondary"
        disabled={unhalt.isPending}
        onClick={(e) => {
          e.stopPropagation();
          unhalt.mutate({ by: "ui-operator" });
        }}
        className="px-2 py-1 text-xs"
        data-testid={`unhalt-button-${s.name}`}
      >
        {unhalt.isPending ? "…" : "Unhalt"}
      </Button>
    );
  }
  return (
    <Button
      variant="danger"
      disabled={halt.isPending}
      onClick={(e) => {
        e.stopPropagation();
        halt.mutate({ reason: "halted from registry", by: "ui-operator" });
      }}
      className="px-2 py-1 text-xs"
      data-testid={`halt-button-${s.name}`}
    >
      {halt.isPending ? "…" : "Halt"}
    </Button>
  );
}

function SortIcon({ active, dir }: { active: boolean; dir: "asc" | "desc" }) {
  if (!active) return <ArrowUpDown size={12} className="inline ml-1 opacity-50" />;
  if (dir === "asc") return <ArrowUp size={12} className="inline ml-1 text-accent" />;
  return <ArrowDown size={12} className="inline ml-1 text-accent" />;
}

export function StrategiesTable({ strategies }: StrategiesTableProps) {
  const [sortKey, setSortKey] = useState<SortKey>("name");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");

  const sorted = useMemo(() => {
    const out = [...strategies];
    out.sort((a, b) => {
      const c = cmp(sortKeyValue(a, sortKey), sortKeyValue(b, sortKey));
      return sortDir === "asc" ? c : -c;
    });
    return out;
  }, [strategies, sortKey, sortDir]);

  function header(label: string, key: SortKey, alignRight = false) {
    const active = sortKey === key;
    return (
      <th
        className={`px-3 py-2 font-medium cursor-pointer select-none ${alignRight ? "text-right" : "text-left"}`}
        onClick={() => {
          if (active) {
            setSortDir((d) => (d === "asc" ? "desc" : "asc"));
          } else {
            setSortKey(key);
            setSortDir(alignRight ? "desc" : "asc");
          }
        }}
      >
        {label}
        <SortIcon active={active} dir={sortDir} />
      </th>
    );
  }

  if (strategies.length === 0) {
    return (
      <p className="text-text-muted text-sm">No strategies match the filters.</p>
    );
  }
  return (
    <div className="overflow-x-auto rounded-md border border-border-subtle">
      <table className="min-w-full text-sm">
        <thead className="bg-surface-raised text-text-muted">
          <tr>
            {header("Name", "name")}
            {header("Mode", "mode")}
            {header("Status", "status")}
            <th className="text-left px-3 py-2 font-medium">Markets</th>
            <th className="text-right px-3 py-2 font-medium">Capital</th>
            {header("Equity", "equity", true)}
            {header("P&L today", "pnl_today", true)}
            {header("P&L all-time", "pnl_all_time", true)}
            {header("Sharpe", "sharpe", true)}
            {header("Max DD", "max_drawdown", true)}
            {header("Last signal", "last_signal_at")}
            <th className="text-right px-3 py-2 font-medium">Actions</th>
          </tr>
        </thead>
        <tbody>
          {sorted.map((s) => (
            <tr key={s.name} className="border-t border-border-subtle">
              <td className="px-3 py-2">
                <Link
                  to={`/strategies/${encodeURIComponent(s.name)}`}
                  className="text-text hover:text-accent font-medium"
                >
                  {s.name}
                </Link>
              </td>
              <td className="px-3 py-2">{modeBadge(s.mode)}</td>
              <td className="px-3 py-2">{statusBadge(s.status)}</td>
              <td className="px-3 py-2 text-text-muted">
                {s.markets.join(", ") || "—"}
              </td>
              <td className="px-3 py-2 text-right">
                {formatMoney(s.capital_allocated, s.capital_currency)}
              </td>
              <td className="px-3 py-2 text-right">
                {formatMoney(s.equity, s.capital_currency)}
              </td>
              <td className="px-3 py-2 text-right">
                {formatSignedMoney(s.pnl_today, s.capital_currency)}
              </td>
              <td className="px-3 py-2 text-right">
                {formatSignedMoney(s.pnl_all_time, s.capital_currency)}
              </td>
              <td className="px-3 py-2 text-right">{formatSharpe(s.sharpe)}</td>
              <td className="px-3 py-2 text-right">
                {formatPct(s.max_drawdown)}
              </td>
              <td className="px-3 py-2 text-text-muted">
                {formatLastSignal(s.last_signal_at)}
              </td>
              <td className="px-3 py-2 text-right">
                <InlineHaltButton s={s} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
