import { Card } from "../../Card";
import {
  formatCriterionName,
  formatCriterionValue,
} from "../../../lib/format";

interface ConfigTabProps {
  config: Record<string, unknown>;
  criteria: Record<string, unknown>;
}

function formatConfigValue(key: string, val: unknown): string {
  if (val === null || val === undefined) return "—";
  if (typeof val === "boolean") return val ? "true" : "false";
  if (typeof val === "number") {
    return formatCriterionValue(key, val);
  }
  if (Array.isArray(val)) {
    return val.map((item) => String(item)).join(", ");
  }
  if (typeof val === "object") {
    return Object.entries(val as Record<string, unknown>)
      .map(([k, v]) => `${k}: ${String(v)}`)
      .join(", ");
  }
  return String(val);
}

function KeyValueTable({
  entries,
  emptyText,
}: {
  entries: [string, unknown][];
  emptyText: string;
}) {
  if (entries.length === 0) {
    return <p className="text-sm text-text-muted">{emptyText}</p>;
  }
  return (
    <div className="overflow-x-auto">
      <table className="min-w-full text-sm">
        <thead className="text-text-muted">
          <tr>
            <th className="text-left px-3 py-1.5 font-medium">Parameter</th>
            <th className="text-right px-3 py-1.5 font-medium">Value</th>
          </tr>
        </thead>
        <tbody>
          {entries.map(([key, value]) => (
            <tr key={key} className="border-t border-border-subtle">
              <td className="px-3 py-2">
                <div className="text-text">{formatCriterionName(key)}</div>
                <div className="text-xs font-mono text-text-faint">{key}</div>
              </td>
              <td className="px-3 py-2 text-right font-mono text-text">
                {formatConfigValue(key, value)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ConfigTab({ config, criteria }: ConfigTabProps) {
  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
      <Card title="Strategy parameters (read-only)">
        <KeyValueTable
          entries={Object.entries(config)}
          emptyText="Using class defaults (no per-row config overrides)."
        />
      </Card>
      <Card title="Configured promotion thresholds">
        <KeyValueTable
          entries={Object.entries(criteria)}
          emptyText="Using class default promotion thresholds."
        />
      </Card>
    </div>
  );
}
