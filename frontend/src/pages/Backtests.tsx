import { useMemo, useState } from "react";
import { Card } from "../components/Card";
import { BacktestDetailModal } from "../components/backtests/BacktestDetailModal";
import { BacktestsTable } from "../components/backtests/BacktestsTable";
import { ComparisonOverlay } from "../components/backtests/ComparisonOverlay";
import { RunBacktestForm } from "../components/backtests/RunBacktestForm";
import { useBacktests } from "../api/hooks/useBacktests";
import { SERIES_PALETTE } from "../lib/chartTheme";

export default function Backtests() {
  const { data, isLoading, isError, error } = useBacktests();
  const [openId, setOpenId] = useState<number | null>(null);
  const [selected, setSelected] = useState<Set<number>>(new Set());

  function toggle(id: number) {
    setSelected((cur) => {
      const next = new Set(cur);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  }

  const sortedSelectedIds = useMemo(
    () => Array.from(selected).sort((a, b) => a - b),
    [selected],
  );

  const colorByRunId = useMemo(() => {
    const map = new Map<number, string>();
    sortedSelectedIds.forEach((id, idx) => {
      map.set(id, SERIES_PALETTE[idx % SERIES_PALETTE.length]!);
    });
    return map;
  }, [sortedSelectedIds]);

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold text-text">Backtests</h1>
      <RunBacktestForm />
      {isLoading ? (
        <p className="text-text-muted text-sm">Loading…</p>
      ) : isError || !data ? (
        <Card title="Failed to load backtests">
          <p className="text-text-muted text-sm">
            {(error as Error)?.message ?? "Unknown error"}
          </p>
        </Card>
      ) : (
        <div className="space-y-2">
          {data.length >= 2 ? (
            <div className="flex items-center justify-between text-xs text-text-muted">
              <span>
                {selected.size < 2
                  ? "Select 2 or more runs using the checkboxes to compare equity curves."
                  : `Comparing ${selected.size} selected runs below.`}
              </span>
              {selected.size > 0 ? (
                <button
                  type="button"
                  onClick={() => setSelected(new Set())}
                  className="text-accent hover:underline"
                >
                  Clear selection
                </button>
              ) : null}
            </div>
          ) : null}
          <BacktestsTable
            runs={data}
            selected={selected}
            colorByRunId={colorByRunId}
            onToggleSelect={toggle}
            onOpenDetail={setOpenId}
          />
        </div>
      )}
      {sortedSelectedIds.length >= 2 ? (
        <ComparisonOverlay ids={sortedSelectedIds} runs={data ?? []} />
      ) : null}
      <BacktestDetailModal runId={openId} onClose={() => setOpenId(null)} />
    </div>
  );
}
