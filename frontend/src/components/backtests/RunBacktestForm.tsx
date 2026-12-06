import { useEffect, useState } from "react";
import { Button } from "../Button";
import { Card } from "../Card";
import { useRunBacktest } from "../../api/hooks/useBacktests";
import { useStrategies } from "../../api/hooks/useStrategies";

const TODAY = new Date().toISOString().slice(0, 10);
const ONE_YEAR_AGO = (() => {
  const d = new Date();
  d.setFullYear(d.getFullYear() - 1);
  return d.toISOString().slice(0, 10);
})();

export function RunBacktestForm() {
  const strategies = useStrategies();
  const run = useRunBacktest();
  const [strategy, setStrategy] = useState("");
  const [start, setStart] = useState(ONE_YEAR_AGO);
  const [end, setEnd] = useState(TODAY);
  const [equity, setEquity] = useState("10000");

  useEffect(() => {
    if (!strategy && strategies.data && strategies.data.length > 0) {
      const base = strategies.data.find((s) => !s.name.endsWith("_paper_twin"));
      setStrategy((base ?? strategies.data[0]!).name);
    }
  }, [strategies.data, strategy]);

  return (
    <Card title="Run new backtest">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-sm">
        <label className="block">
          <span className="text-text-muted">Strategy</span>
          <select
            value={strategy}
            onChange={(e) => setStrategy(e.target.value)}
            className="mt-1 w-full rounded-md border border-border-subtle bg-surface-raised px-3 py-2 text-text"
          >
            {(strategies.data ?? []).map((s) => (
              <option key={s.name} value={s.name}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="text-text-muted">Initial equity (EUR)</span>
          <input
            type="number"
            value={equity}
            onChange={(e) => setEquity(e.target.value)}
            className="mt-1 w-full rounded-md border border-border-subtle bg-surface-raised px-3 py-2 text-text"
          />
        </label>
        <label className="block">
          <span className="text-text-muted">Start date</span>
          <input
            type="date"
            value={start}
            onChange={(e) => setStart(e.target.value)}
            className="mt-1 w-full rounded-md border border-border-subtle bg-surface-raised px-3 py-2 text-text"
          />
        </label>
        <label className="block">
          <span className="text-text-muted">End date</span>
          <input
            type="date"
            value={end}
            onChange={(e) => setEnd(e.target.value)}
            className="mt-1 w-full rounded-md border border-border-subtle bg-surface-raised px-3 py-2 text-text"
          />
        </label>
      </div>
      <div className="mt-3 flex items-center gap-3">
        <Button
          variant="primary"
          disabled={run.isPending || !strategy || !start || !end || !equity}
          onClick={() =>
            run.mutate({
              strategy_name: strategy,
              start_date: start,
              end_date: end,
              initial_equity: equity,
            })
          }
        >
          {run.isPending ? "Running…" : "Run backtest"}
        </Button>
        {run.isError ? (
          <span className="text-negative text-xs">
            {(run.error as Error)?.message ?? "Run failed"}
          </span>
        ) : null}
        {run.isSuccess ? (
          <span className="text-positive text-xs">
            Saved run #{run.data.id}
          </span>
        ) : null}
      </div>
    </Card>
  );
}
