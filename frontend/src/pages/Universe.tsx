import { useEffect, useState } from "react";
import { Card } from "../components/Card";
import { Tabs } from "../components/Tabs";
import { useMarkets } from "../api/hooks/useSystem";
import { useUniverse } from "../api/hooks/useUniverse";
import { UniverseRow } from "../components/universe/UniverseRow";
import { UniverseAddModal } from "../components/universe/UniverseAddModal";
import { UniverseHistoryCard } from "../components/universe/UniverseHistoryCard";

function UniverseTable({ market }: { market: string }) {
  const { data, isLoading, isError, error } = useUniverse(market);
  const [adding, setAdding] = useState(false);

  const addButton = (
    <button
      type="button"
      onClick={() => setAdding(true)}
      className="px-3 py-1 rounded bg-accent text-bg text-xs font-medium"
    >
      Add ticker
    </button>
  );

  if (isLoading) {
    return (
      <Card title={`Universe — ${market}`}>
        <p className="text-text-muted text-sm">Loading…</p>
      </Card>
    );
  }
  if (isError || !data) {
    return (
      <Card title={`Universe — ${market}`}>
        <p className="text-text-muted text-sm">
          {(error as Error)?.message ?? "Unknown error"}
        </p>
      </Card>
    );
  }

  return (
    <>
      <Card title={`Universe — ${market}`} right={addButton}>
        {data.tickers.length === 0 ? (
          <p className="text-text-muted text-sm">
            No tickers in this market's universe yet. Click <em>Add ticker</em> to start.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead className="text-text-muted">
                <tr>
                  <th className="text-left px-3 py-2 font-medium">Ticker</th>
                  <th className="text-right px-3 py-2 font-medium">Bars</th>
                  <th className="text-left px-3 py-2 font-medium">Last ingest</th>
                  <th className="text-left px-3 py-2 font-medium">Used by</th>
                  <th className="text-right px-3 py-2 font-medium"></th>
                </tr>
              </thead>
              <tbody>
                {data.tickers.map((t) => (
                  <UniverseRow key={t.ticker} market={market} entry={t} />
                ))}
              </tbody>
            </table>
          </div>
        )}
        <UniverseHistoryCard market={market} />
      </Card>
      {adding && (
        <UniverseAddModal market={market} onClose={() => setAdding(false)} />
      )}
    </>
  );
}

export default function Universe() {
  const markets = useMarkets();
  const [active, setActive] = useState<string>("");

  useEffect(() => {
    if (markets.data && markets.data.length > 0 && !active) {
      setActive(markets.data[0]!.code);
    }
  }, [markets.data, active]);

  if (markets.isLoading) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold text-text">Universe</h1>
        <p className="text-text-muted text-sm">Loading…</p>
      </div>
    );
  }
  if (markets.isError || !markets.data) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold text-text">Universe</h1>
        <Card title="Failed to load">
          <p className="text-text-muted text-sm">
            {(markets.error as Error)?.message ?? "Unknown error"}
          </p>
        </Card>
      </div>
    );
  }
  if (markets.data.length === 0) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold text-text">Universe</h1>
        <p className="text-text-muted text-sm">No markets registered yet.</p>
      </div>
    );
  }
  const tabs = markets.data.map((m) => ({
    id: m.code,
    label: m.code,
    content: <UniverseTable market={m.code} />,
  }));
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold text-text">Universe</h1>
      <Tabs tabs={tabs} activeId={active} onChange={setActive} />
    </div>
  );
}
