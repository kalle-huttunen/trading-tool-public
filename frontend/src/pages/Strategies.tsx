import { useMemo, useState } from "react";
import { Card } from "../components/Card";
import { StrategiesTable } from "../components/strategies/StrategiesTable";
import {
  StrategyFilters,
  type FilterState,
} from "../components/strategies/StrategyFilters";
import { useStrategies } from "../api/hooks/useStrategies";

const INITIAL_FILTERS: FilterState = {
  mode: "all",
  status: "all",
  market: "all",
  showTwins: false,
};

export default function Strategies() {
  const { data, isLoading, isError, error } = useStrategies();
  const [filters, setFilters] = useState<FilterState>(INITIAL_FILTERS);

  const markets = useMemo(() => {
    const set = new Set<string>();
    for (const s of data ?? []) {
      for (const m of s.markets) set.add(m);
    }
    return Array.from(set).sort();
  }, [data]);

  const twinCount = useMemo(
    () =>
      (data ?? []).filter(
        (s) => Boolean(s.is_paper_twin) || s.name.endsWith("_paper_twin"),
      ).length,
    [data],
  );

  const filtered = useMemo(() => {
    return (data ?? []).filter((s) => {
      const isTwin = Boolean(s.is_paper_twin) || s.name.endsWith("_paper_twin");
      if (!filters.showTwins && isTwin) return false;
      if (filters.mode !== "all" && s.mode !== filters.mode) return false;
      if (filters.status !== "all" && s.status !== filters.status) return false;
      if (filters.market !== "all" && !s.markets.includes(filters.market))
        return false;
      return true;
    });
  }, [data, filters]);

  if (isLoading) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold text-text">Strategies</h1>
        <p className="text-text-muted text-sm">Loading…</p>
      </div>
    );
  }
  if (isError || !data) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold text-text">Strategies</h1>
        <Card title="Failed to load strategies">
          <p className="text-text-muted text-sm">
            {(error as Error)?.message ?? "Unknown error"}
          </p>
        </Card>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold text-text">Strategies</h1>
      <StrategyFilters
        filters={filters}
        onChange={setFilters}
        markets={markets}
        twinCount={twinCount}
      />
      <StrategiesTable strategies={filtered} />
    </div>
  );
}
