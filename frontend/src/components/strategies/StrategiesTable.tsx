import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import type { StrategyListItem } from "../../types/strategies";
import { Badge } from "../Badge";
import { Button } from "../Button";
import { Modal } from "../Modal";
import {
  formatMoney,
  formatPct,
  formatSignedMoney,
  formatUtcTimestamp,
  pnlToneClass,
} from "../../lib/format";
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

function modeBadge(mode: "live" | "paper", isTwin: boolean) {
  if (isTwin) return <Badge variant="neutral">shadow twin</Badge>;
  return mode === "live" ? (
    <Badge variant="ok">live</Badge>
  ) : (
    <Badge variant="neutral">paper</Badge>
  );
}

function statusBadge(
  status: "enabled" | "halted" | "draft",
  reason?: string | null,
) {
  if (status === "halted") {
    return (
      <span title={reason ? `Halted: ${reason}` : "Halted"}>
        <Badge variant="error">halted</Badge>
      </span>
    );
  }
  if (status === "draft") return <Badge variant="warn">draft</Badge>;
  return <Badge variant="neutral">enabled</Badge>;
}

function formatSharpe(v: number | null): string {
  if (v === null || !Number.isFinite(v)) return "—";
  return v.toFixed(2);
}

function compareNonNull(a: string | number, b: string | number): number {
  if (typeof a === "number" && typeof b === "number") return a - b;
  return String(a).localeCompare(String(b));
}

function sortKeyValue(
  s: StrategyListItem,
  key: SortKey,
): string | number | null {
  switch (key) {
    case "name":
      return s.name;
    case "mode":
      return s.mode;
    case "status":
      return s.status;
    case "equity":
      return s.equity !== null ? Number(s.equity) : null;
    case "pnl_today":
      return s.pnl_today !== null ? Number(s.pnl_today) : null;
    case "pnl_all_time":
      return s.pnl_all_time !== null ? Number(s.pnl_all_time) : null;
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
  const [confirmUnhalt, setConfirmUnhalt] = useState(false);
  const err = (halt.error ?? unhalt.error) as Error | null;

  if (s.status === "halted") {
    return (
      <div className="inline-flex flex-col items-end gap-1">
        <Button
          variant="secondary"
          disabled={unhalt.isPending}
          onClick={(e) => {
            e.stopPropagation();
            if (s.mode === "live") {
              setConfirmUnhalt(true);
            } else {
              unhalt.mutate({ by: "ui-operator" });
            }
          }}
          className="px-2 py-1 text-xs"
          data-testid={`unhalt-button-${s.name}`}
        >
          {unhalt.isPending ? "…" : "Unhalt"}
        </Button>
        {err ? <span className="text-xs text-negative">{err.message}</span> : null}
        <Modal
          open={confirmUnhalt}
          onClose={() => setConfirmUnhalt(false)}
          title={`Resume live strategy ${s.name}?`}
          footer={
            <>
              <Button
                variant="secondary"
                onClick={() => setConfirmUnhalt(false)}
                disabled={unhalt.isPending}
              >
                Cancel
              </Button>
              <Button
                variant="warning"
                disabled={unhalt.isPending}
                onClick={() =>
                  unhalt.mutate(
                    { by: "ui-operator" },
                    { onSuccess: () => setConfirmUnhalt(false) },
                  )
                }
              >
                {unhalt.isPending ? "Resuming…" : "Confirm unhalt"}
              </Button>
            </>
          }
        >
          <p className="text-text">
            This strategy runs in <strong className="text-accent">live</strong>{" "}
            mode and will resume order evaluation on the next scheduled tick.
          </p>
          {s.halted_reason ? (
            <p className="mt-2 rounded border border-border-subtle bg-surface-raised p-2 text-xs text-warning">
              Halt reason: {s.halted_reason}
            </p>
          ) : null}
        </Modal>
      </div>
    );
  }
  return (
    <div className="inline-flex flex-col items-end gap-1">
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
      {err ? <span className="text-xs text-negative">{err.message}</span> : null}
    </div>
  );
}

function SortIcon({ active, dir }: { active: boolean; dir: "asc" | "desc" }) {
  if (!active)
    return <ArrowUpDown size={12} className="inline ml-1 opacity-50" />;
  if (dir === "asc")
    return <ArrowUp size={12} className="inline ml-1 text-accent" />;
  return <ArrowDown size={12} className="inline ml-1 text-accent" />;
}

export function StrategiesTable({ strategies }: StrategiesTableProps) {
  const [sortKey, setSortKey] = useState<SortKey>("name");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");

  const sorted = useMemo(() => {
    const out = [...strategies];
    out.sort((a, b) => {
      const av = sortKeyValue(a, sortKey);
      const bv = sortKeyValue(b, sortKey);
      // Keep missing ("—") values at the bottom in both sort directions.
      if (av === null && bv === null) return 0;
      if (av === null) return 1;
      if (bv === null) return -1;
      const c = compareNonNull(av, bv);
      return sortDir === "asc" ? c : -c;
    });
    return out;
  }, [strategies, sortKey, sortDir]);

  function header(label: string, key: SortKey, alignRight = false) {
    const active = sortKey === key;
    const ariaSort = !active
      ? "none"
      : sortDir === "asc"
        ? "ascending"
        : "descending";
    return (
      <th
        aria-sort={ariaSort}
        className={`px-3 py-2 font-medium ${alignRight ? "text-right" : "text-left"}`}
      >
        <button
          type="button"
          onClick={() => {
            if (active) {
              setSortDir((d) => (d === "asc" ? "desc" : "asc"));
            } else {
              setSortKey(key);
              setSortDir(alignRight ? "desc" : "asc");
            }
          }}
          className={`inline-flex items-center hover:text-text select-none ${
            alignRight ? "justify-end" : "justify-start"
          }`}
        >
          <span>{label}</span>
          <SortIcon active={active} dir={sortDir} />
        </button>
      </th>
    );
  }

  if (strategies.length === 0) {
    return (
      <p className="text-text-muted text-sm">
        No strategies match the filters.
      </p>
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
          {sorted.map((s) => {
            const isTwin =
              Boolean(s.is_paper_twin) || s.name.endsWith("_paper_twin");
            return (
              <tr key={s.name} className="border-t border-border-subtle">
                <td className="px-3 py-2">
                  <Link
                    to={`/strategies/${encodeURIComponent(s.name)}`}
                    className={`hover:text-accent font-medium ${
                      isTwin ? "text-text-muted pl-3" : "text-text"
                    }`}
                  >
                    {s.name}
                  </Link>
                </td>
                <td className="px-3 py-2">{modeBadge(s.mode, isTwin)}</td>
                <td className="px-3 py-2">
                  {statusBadge(s.status, s.halted_reason)}
                </td>
                <td className="px-3 py-2 text-text-muted">
                  {s.markets.join(", ") || "—"}
                </td>
                <td className="px-3 py-2 text-right">
                  {formatMoney(s.capital_allocated, s.capital_currency)}
                </td>
                <td className="px-3 py-2 text-right font-medium">
                  {formatMoney(s.equity, s.capital_currency)}
                </td>
                <td className={`px-3 py-2 text-right ${pnlToneClass(s.pnl_today)}`}>
                  {formatSignedMoney(s.pnl_today, s.capital_currency)}
                </td>
                <td
                  className={`px-3 py-2 text-right ${pnlToneClass(s.pnl_all_time)}`}
                >
                  {formatSignedMoney(s.pnl_all_time, s.capital_currency)}
                </td>
                <td className="px-3 py-2 text-right">{formatSharpe(s.sharpe)}</td>
                <td
                  className={`px-3 py-2 text-right ${
                    s.max_drawdown !== null && s.max_drawdown < -0.05
                      ? "text-negative"
                      : "text-text"
                  }`}
                >
                  {formatPct(s.max_drawdown)}
                </td>
                <td className="px-3 py-2 text-text-muted whitespace-nowrap">
                  {formatUtcTimestamp(s.last_signal_at)}
                </td>
                <td className="px-3 py-2 text-right">
                  <InlineHaltButton s={s} />
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
