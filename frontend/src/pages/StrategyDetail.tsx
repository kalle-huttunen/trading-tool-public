import { ArrowLeft, ShieldAlert } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useLocation, useParams, useSearchParams } from "react-router-dom";
import { Badge } from "../components/Badge";
import { Button } from "../components/Button";
import { Card } from "../components/Card";
import { Tabs } from "../components/Tabs";
import { DemoteModal } from "../components/strategies/DemoteModal";
import { HaltButton } from "../components/strategies/HaltButton";
import { ConfigTab } from "../components/strategies/tabs/ConfigTab";
import { PerformanceTab } from "../components/strategies/tabs/PerformanceTab";
import { PositionsTab } from "../components/strategies/tabs/PositionsTab";
import { ActivityTab } from "../components/strategies/tabs/ActivityTab";
import { CriteriaTab } from "../components/strategies/tabs/CriteriaTab";
import { QuarantinesTable } from "../components/strategies/QuarantinesTable";
import { useStrategyDetail } from "../api/hooks/useStrategyDetail";
import { useStrategyQuarantines } from "../api/hooks/useQuarantines";
import { useHealth } from "../api/hooks/useHealth";
import {
  formatMoney,
  formatPct,
  formatSignedMoney,
  formatUtcTimestamp,
  pnlToneClass,
} from "../lib/format";

const VALID_TABS = [
  "performance",
  "positions",
  "activity",
  "criteria",
  "config",
  "quarantines",
] as const;

type TabId = (typeof VALID_TABS)[number];

function isValidTab(v: string | null | undefined): v is TabId {
  return Boolean(v && (VALID_TABS as readonly string[]).includes(v));
}

function statusVariant(status: "enabled" | "halted" | "draft") {
  if (status === "halted") return "error" as const;
  if (status === "draft") return "warn" as const;
  return "neutral" as const;
}

export default function StrategyDetail() {
  const { name } = useParams<{ name: string }>();
  const location = useLocation();
  const [searchParams, setSearchParams] = useSearchParams();
  const hashTab = location.hash.replace(/^#/, "");
  const queryTab = searchParams.get("tab");
  const initialTab: TabId = isValidTab(hashTab)
    ? hashTab
    : isValidTab(queryTab)
      ? queryTab
      : "performance";

  const [active, setActive] = useState<TabId>(initialTab);
  const [demoting, setDemoting] = useState(false);

  useEffect(() => {
    const h = location.hash.replace(/^#/, "");
    const q = searchParams.get("tab");
    if (isValidTab(h)) {
      setActive(h);
    } else if (isValidTab(q)) {
      setActive(q);
    }
  }, [location.hash, searchParams]);

  function handleTabChange(next: TabId) {
    setActive(next);
    const nextParams = new URLSearchParams(searchParams);
    if (next === "performance") {
      nextParams.delete("tab");
    } else {
      nextParams.set("tab", next);
    }
    setSearchParams(nextParams, { replace: true });
  }

  const { data, isLoading, isError, error } = useStrategyDetail(name ?? "");
  const { data: quarantinesData } = useStrategyQuarantines(name ?? "");
  const { data: health } = useHealth();

  if (!name) return <p className="text-text-muted text-sm">No strategy name.</p>;
  if (isLoading) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold text-text">Strategy: {name}</h1>
        <p className="text-text-muted text-sm">Loading…</p>
      </div>
    );
  }
  if (isError || !data) {
    return (
      <div className="space-y-4">
        <Link
          to="/strategies"
          className="inline-flex items-center gap-1.5 text-xs text-text-muted hover:text-accent"
        >
          <ArrowLeft size={14} />
          Strategies
        </Link>
        <h1 className="text-2xl font-semibold text-text">Strategy: {name}</h1>
        <Card title="Not found">
          <p className="text-text-muted text-sm">
            {(error as Error)?.message ?? "Unknown error"}
          </p>
        </Card>
      </div>
    );
  }

  const isTwin = Boolean(data.is_paper_twin) || data.name.endsWith("_paper_twin");
  const parentName = isTwin ? data.name.replace(/_paper_twin$/, "") : null;
  const quarantineCount = quarantinesData?.items.length ?? 0;
  const currency = data.capital_currency;

  const tabs = [
    {
      id: "performance",
      label: "Performance",
      content: (
        <PerformanceTab
          name={data.name}
          mode={data.mode}
          currency={currency}
          isPaperTwin={isTwin}
        />
      ),
    },
    {
      id: "positions",
      label: "Positions",
      content: (
        <PositionsTab
          name={data.name}
          cashBalance={data.cash_balance ?? null}
          currency={currency}
        />
      ),
    },
    {
      id: "activity",
      label: "Activity",
      content: <ActivityTab name={data.name} />,
    },
    {
      id: "criteria",
      label: "Criteria",
      content: <CriteriaTab name={data.name} />,
    },
    {
      id: "config",
      label: "Config",
      content: (
        <ConfigTab config={data.config} criteria={data.promotion_criteria} />
      ),
    },
    {
      id: "quarantines",
      label: "Quarantines",
      badge: quarantineCount > 0 ? quarantineCount : undefined,
      content: <QuarantinesTable items={quarantinesData?.items ?? []} />,
    },
  ];

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2 text-xs text-text-muted">
        <Link
          to="/strategies"
          className="inline-flex items-center gap-1 hover:text-accent"
        >
          <ArrowLeft size={14} />
          Strategies
        </Link>
        {parentName ? (
          <>
            <span>/</span>
            <Link
              to={`/strategies/${encodeURIComponent(parentName)}`}
              className="hover:text-accent"
            >
              {parentName}
            </Link>
          </>
        ) : null}
      </div>

      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <h1 className="text-2xl font-semibold text-text">{data.name}</h1>
          <Badge variant={data.mode === "live" ? "ok" : "neutral"}>
            {isTwin ? "shadow twin" : data.mode}
          </Badge>
          <Badge variant={statusVariant(data.status)}>{data.status}</Badge>
          <span className="text-text-faint text-sm">
            {data.markets.join(", ")}
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {data.mode === "live" ? (
            <Button variant="secondary" onClick={() => setDemoting(true)}>
              Demote to paper
            </Button>
          ) : null}
          <HaltButton
            strategyName={data.name}
            isHalted={data.status === "halted"}
            mode={data.mode}
            haltedReason={data.halted_reason}
          />
        </div>
      </div>

      {data.status === "halted" ? (
        <div className="rounded-md border border-negative/40 bg-negative/10 px-4 py-3 text-sm text-text flex items-start gap-2.5">
          <ShieldAlert size={18} className="text-negative mt-0.5 shrink-0" />
          <div>
            <p className="font-medium text-negative">Strategy is halted</p>
            <p className="text-xs text-text-muted mt-0.5">
              {data.halted_reason
                ? `Reason: ${data.halted_reason}`
                : "Order execution is paused until unhalted."}
              {data.halted_by ? ` · by ${data.halted_by}` : ""}
              {data.halted_at
                ? ` · ${formatUtcTimestamp(data.halted_at)}`
                : ""}
            </p>
          </div>
        </div>
      ) : null}

      {data.mode === "live" && health && !health.live_trading_enabled ? (
        <div className="rounded-md border border-warning/40 bg-warning/10 px-4 py-2.5 text-xs text-text flex items-center justify-between gap-2">
          <span>
            This strategy is in <strong>live</strong> mode, while master{" "}
            <code className="font-mono">live_trading_enabled</code> is{" "}
            <strong>false</strong>. Live orders remain blocked at the pre-trade
            gate.
          </span>
          <Link to="/settings" className="text-accent hover:underline shrink-0">
            Settings →
          </Link>
        </div>
      ) : null}

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        <Card>
          <p className="text-text-muted text-xs uppercase tracking-wide">
            Allocated capital
          </p>
          <p className="mt-1 text-lg font-semibold text-text">
            {formatMoney(data.capital_allocated, currency)}
          </p>
        </Card>
        <Card>
          <p className="text-text-muted text-xs uppercase tracking-wide">
            Cash
          </p>
          <p className="mt-1 text-lg font-semibold text-text">
            {formatMoney(data.cash_balance ?? null, currency)}
          </p>
        </Card>
        <Card>
          <p className="text-text-muted text-xs uppercase tracking-wide">
            Current equity
          </p>
          <p className="mt-1 text-lg font-semibold text-text">
            {formatMoney(data.equity ?? null, currency)}
          </p>
        </Card>
        <Card>
          <p className="text-text-muted text-xs uppercase tracking-wide">
            Today&apos;s P&amp;L
          </p>
          <p
            className={`mt-1 text-lg font-semibold ${pnlToneClass(data.pnl_today)}`}
          >
            {formatSignedMoney(data.pnl_today ?? null, currency)}
          </p>
        </Card>
        <Card>
          <p className="text-text-muted text-xs uppercase tracking-wide">
            All-time P&amp;L
          </p>
          <p
            className={`mt-1 text-lg font-semibold ${pnlToneClass(data.pnl_all_time)}`}
          >
            {formatSignedMoney(data.pnl_all_time ?? null, currency)}
          </p>
        </Card>
        <Card>
          <p className="text-text-muted text-xs uppercase tracking-wide">
            Max DD · Sharpe
          </p>
          <p className="mt-1 text-lg font-semibold text-text">
            {formatPct(data.max_drawdown ?? null)} ·{" "}
            {data.sharpe !== null && data.sharpe !== undefined
              ? data.sharpe.toFixed(2)
              : "—"}
          </p>
        </Card>
      </div>

      <Tabs
        tabs={tabs}
        activeId={active}
        onChange={(id) => handleTabChange(id as TabId)}
      />

      <DemoteModal
        strategyName={data.name}
        open={demoting}
        onClose={() => setDemoting(false)}
      />
    </div>
  );
}
