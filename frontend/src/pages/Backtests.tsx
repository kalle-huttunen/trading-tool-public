import { useState } from "react";
import { Card } from "../components/Card";
import { BacktestDetailModal } from "../components/backtests/BacktestDetailModal";
import { BacktestsTable } from "../components/backtests/BacktestsTable";
import { ComparisonOverlay } from "../components/backtests/ComparisonOverlay";
import { RunBacktestForm } from "../components/backtests/RunBacktestForm";
import { useBacktests } from "../api/hooks/useBacktests";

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
        <BacktestsTable
          runs={data}
          selected={selected}
          onToggleSelect={toggle}
          onOpenDetail={setOpenId}
        />
      )}
      {selected.size >= 2 ? (
        <ComparisonOverlay ids={Array.from(selected).sort()} />
      ) : null}
      <BacktestDetailModal runId={openId} onClose={() => setOpenId(null)} />
    </div>
  );
}
