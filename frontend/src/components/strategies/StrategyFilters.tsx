import type { StrategyMode, StrategyStatus } from "../../types/strategies";

export interface FilterState {
  mode: StrategyMode | "all";
  status: StrategyStatus | "all";
  market: string | "all";
  showTwins: boolean;
}

interface StrategyFiltersProps {
  filters: FilterState;
  onChange: (next: FilterState) => void;
  markets: string[];
  twinCount?: number;
}

interface SelectOption<T extends string> {
  value: T;
  label: string;
}

function Select<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: SelectOption<T>[];
  onChange: (next: T) => void;
}) {
  return (
    <label className="flex items-center gap-2 text-sm text-text-muted">
      {label}
      <select
        value={value}
        onChange={(e) => onChange(e.target.value as T)}
        className="rounded-md border border-border-subtle bg-surface-raised px-2 py-1 text-text"
      >
        {options.map((opt) => (
          <option key={opt.value} value={opt.value}>
            {opt.label}
          </option>
        ))}
      </select>
    </label>
  );
}

export function StrategyFilters({
  filters,
  onChange,
  markets,
  twinCount = 0,
}: StrategyFiltersProps) {
  return (
    <div className="flex flex-wrap items-center gap-4">
      <Select
        label="Mode"
        value={filters.mode}
        options={[
          { value: "all", label: "All" },
          { value: "live", label: "Live" },
          { value: "paper", label: "Paper" },
        ]}
        onChange={(mode) => onChange({ ...filters, mode })}
      />
      <Select
        label="Status"
        value={filters.status}
        options={[
          { value: "all", label: "All" },
          { value: "enabled", label: "Enabled" },
          { value: "halted", label: "Halted" },
          { value: "draft", label: "Draft" },
        ]}
        onChange={(status) => onChange({ ...filters, status })}
      />
      <Select
        label="Market"
        value={filters.market}
        options={[
          { value: "all", label: "All" },
          ...markets.map((m) => ({ value: m, label: m })),
        ]}
        onChange={(market) => onChange({ ...filters, market })}
      />
      {twinCount > 0 ? (
        <label className="flex items-center gap-2 text-sm text-text-muted cursor-pointer">
          <input
            type="checkbox"
            checked={filters.showTwins}
            onChange={(e) =>
              onChange({ ...filters, showTwins: e.target.checked })
            }
          />
          Show shadow paper twins ({twinCount})
        </label>
      ) : null}
    </div>
  );
}
