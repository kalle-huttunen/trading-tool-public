import { useState } from "react";
import { Card } from "../components/Card";
import { AlertsList } from "../components/dashboard/AlertsList";
import { EquityCurve } from "../components/dashboard/EquityCurve";
import { MetricsTiles } from "../components/dashboard/MetricsTiles";
import { StrategyCardGrid } from "../components/dashboard/StrategyCardGrid";
import { useDashboardSummary } from "../api/hooks/useDashboardSummary";

const RANGES: { label: string; days: number }[] = [
  { label: "7d", days: 7 },
  { label: "30d", days: 30 },
  { label: "90d", days: 90 },
  { label: "1y", days: 365 },
];

export default function Dashboard() {
  const [days, setDays] = useState<number>(30);
  const { data, isLoading, isError, error } = useDashboardSummary(days);

  const rangeSelector = (
    <div
      role="tablist"
      aria-label="Dashboard time window"
      className="inline-flex rounded-md border border-border-subtle bg-surface-raised text-xs"
    >
      {RANGES.map((r) => (
        <button
          key={r.days}
          type="button"
          role="tab"
          aria-selected={days === r.days}
          onClick={() => setDays(r.days)}
          className={
            "px-3 py-1.5 first:rounded-l-md last:rounded-r-md transition-colors " +
            (days === r.days
              ? "bg-accent text-accent-fg font-medium"
              : "text-text-muted hover:text-text")
          }
        >
          {r.label}
        </button>
      ))}
    </div>
  );

  if (isLoading) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold text-text">Dashboard</h1>
        <p className="text-text-muted text-sm">Loading…</p>
      </div>
    );
  }
  if (isError || !data) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold text-text">Dashboard</h1>
        <Card title="Failed to load dashboard">
          <p className="text-text-muted text-sm">
            {(error as Error)?.message ?? "Unknown error"}
          </p>
        </Card>
      </div>
    );
  }

  const currency = data.currency ?? "USD";
  const hasActiveAlerts = data.alerts.length > 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-semibold text-text">Dashboard</h1>
        <div className="flex items-center gap-3">
          {rangeSelector}
          <span className="text-text-faint text-xs">As of {data.asof}</span>
        </div>
      </div>

      {hasActiveAlerts ? (
        <Card title={`Active alerts (${data.alerts.length})`}>
          <AlertsList alerts={data.alerts} />
        </Card>
      ) : null}

      <MetricsTiles
        totals={data.totals}
        currency={currency}
        windowDays={days}
      />

      <Card
        title={`Equity curve (${days} days)`}
        right={
          data.fx_converted
            ? `${currency} (FX converted)`
            : `${currency} (native, unconverted)`
        }
      >
        <EquityCurve points={data.equity_curve} currency={currency} />
      </Card>

      <Card title="Strategies">
        <StrategyCardGrid strategies={data.strategies} windowDays={days} />
      </Card>

      {!hasActiveAlerts ? (
        <Card title="Alerts">
          <AlertsList alerts={data.alerts} />
        </Card>
      ) : null}
    </div>
  );
}
