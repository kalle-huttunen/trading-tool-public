import { useEffect, useMemo, useState } from "react";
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

  const primaryStrategies = useMemo(
    () =>
      (strategies.data ?? []).filter(
        (s) => !s.is_paper_twin && !s.name.endsWith("_paper_twin"),
      ),
    [strategies.data],
  );

  useEffect(() => {
    if (!strategy && primaryStrategies.length > 0) {
      setStrategy(primaryStrategies[0]!.name);
    }
  }, [primaryStrategies, strategy]);

  const selectedStrategy = primaryStrategies.find((s) => s.name === strategy);
  const currency = selectedStrategy?.capital_currency || "USD";

  const equityNum = Number(equity);
  const invalidEquity = !Number.isFinite(equityNum) || equityNum <= 0;
  const invalidDates = Boolean(start && end && start >= end);
  const canRun =
    !run.isPending &&
    Boolean(strategy) &&
    Boolean(start) &&
    Boolean(end) &&
    !invalidEquity &&
    !invalidDates;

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
            {primaryStrategies.map((s) => (
              <option key={s.name} value={s.name}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="text-text-muted">Initial equity ({currency})</span>
          <input
            type="number"
            min="1"
            step="100"
            value={equity}
            onChange={(e) => setEquity(e.target.value)}
            className="mt-1 w-full rounded-md border border-border-subtle bg-surface-raised px-3 py-2 text-text"
          />
        </label>
        <label className="block">
          <span className="text-text-muted">Start date (YYYY-MM-DD)</span>
          <input
            type="date"
            value={start}
            onChange={(e) => setStart(e.target.value)}
            className="mt-1 w-full rounded-md border border-border-subtle bg-surface-raised px-3 py-2 text-text"
          />
        </label>
        <label className="block">
          <span className="text-text-muted">End date (YYYY-MM-DD)</span>
          <input
            type="date"
            value={end}
            onChange={(e) => setEnd(e.target.value)}
            className="mt-1 w-full rounded-md border border-border-subtle bg-surface-raised px-3 py-2 text-text"
          />
        </label>
      </div>
      {invalidDates ? (
        <p className="mt-2 text-xs text-negative">
          Start date must be earlier than end date.
        </p>
      ) : null}
      {invalidEquity && equity.length > 0 ? (
        <p className="mt-2 text-xs text-negative">
          Initial equity must be greater than zero.
        </p>
      ) : null}
      <div className="mt-3 flex items-center gap-3">
        <Button
          variant="primary"
          disabled={!canRun}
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
