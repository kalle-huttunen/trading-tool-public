import { useState } from "react";
import { Badge } from "../components/Badge";
import { Button } from "../components/Button";
import { Card } from "../components/Card";
import { useMarkets } from "../api/hooks/useSystem";

function reachabilityBadge(
  reachable: boolean | null,
  status: string | null,
) {
  if (reachable === null)
    return <span className="text-text-faint text-xs">Not probed</span>;
  return (
    <Badge variant={reachable ? "ok" : "error"}>
      {reachable ? "reachable" : "down"}
      {status ? ` · ${status}` : ""}
    </Badge>
  );
}

export default function Markets() {
  const [probe, setProbe] = useState(false);
  const { data, isLoading, isFetching, isError, error, refetch } =
    useMarkets(probe);

  function handleProbe() {
    if (probe) {
      void refetch();
    } else {
      setProbe(true);
    }
  }

  if (isLoading) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold text-text">Markets</h1>
        <p className="text-text-muted text-sm">Loading…</p>
      </div>
    );
  }
  if (isError || !data) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold text-text">Markets</h1>
        <Card title="Failed to load">
          <p className="text-text-muted text-sm">
            {(error as Error)?.message ?? "Unknown error"}
          </p>
        </Card>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold text-text">Markets</h1>
        <Button
          variant="secondary"
          disabled={isFetching}
          onClick={handleProbe}
        >
          {isFetching ? "Probing…" : "Probe brokers"}
        </Button>
      </div>
      <div className="overflow-x-auto rounded-md border border-border-subtle">
        <table className="min-w-full text-sm">
          <thead className="bg-surface-raised text-text-muted">
            <tr>
              <th className="text-left px-3 py-2 font-medium">Code</th>
              <th className="text-left px-3 py-2 font-medium">Currency</th>
              <th className="text-left px-3 py-2 font-medium">Calendar</th>
              <th className="text-left px-3 py-2 font-medium">Timezone</th>
              <th className="text-left px-3 py-2 font-medium">Broker</th>
              <th className="text-left px-3 py-2 font-medium">Last ingest</th>
              <th className="text-right px-3 py-2 font-medium">
                FX → reporting
              </th>
              <th className="text-left px-3 py-2 font-medium">Reachability</th>
            </tr>
          </thead>
          <tbody>
            {data.map((m) => (
              <tr key={m.code} className="border-t border-border-subtle">
                <td className="px-3 py-2 text-text font-medium">{m.code}</td>
                <td className="px-3 py-2 text-text">{m.currency}</td>
                <td className="px-3 py-2 text-text-muted">{m.calendar}</td>
                <td className="px-3 py-2 text-text-muted">{m.timezone}</td>
                <td className="px-3 py-2 text-text-muted">
                  {m.broker_binding}
                </td>
                <td className="px-3 py-2 text-text-muted">
                  {m.last_ingest_at ?? "never"}
                </td>
                <td className="px-3 py-2 text-right text-text">
                  {m.fx_rate_to_reporting
                    ? Number(m.fx_rate_to_reporting).toFixed(4)
                    : "—"}
                </td>
                <td className="px-3 py-2">
                  {reachabilityBadge(m.broker_reachable, m.broker_status)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
