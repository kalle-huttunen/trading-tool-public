import { Check, X } from "lucide-react";
import { Card } from "../../Card";
import { useStrategyCriteria } from "../../../api/hooks/useStrategyCriteria";
import {
  formatCriterionName,
  formatCriterionValue,
} from "../../../lib/format";

interface CriteriaTabProps {
  name: string;
}

export function CriteriaTab({ name }: CriteriaTabProps) {
  const { data, isLoading, isError } = useStrategyCriteria(name);
  if (isLoading) return <p className="text-text-muted text-sm">Loading…</p>;
  if (isError || !data) {
    return <p className="text-text-muted text-sm">Failed to load criteria.</p>;
  }
  return (
    <Card
      title="Promotion criteria"
      right={
        <span className={data.all_passed ? "text-positive" : "text-warning"}>
          {data.all_passed ? "all passing" : "not ready"}
        </span>
      }
    >
      <ul className="space-y-2">
        {data.criteria.map((c) => (
          <li
            key={c.name}
            className="flex items-start gap-3 rounded-md border border-border-subtle bg-surface-raised p-3"
          >
            {c.passed ? (
              <Check size={18} className="mt-0.5 text-positive shrink-0" />
            ) : (
              <X size={18} className="mt-0.5 text-negative shrink-0" />
            )}
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-baseline gap-2">
                <p className="text-sm font-medium text-text">
                  {formatCriterionName(c.name)}
                </p>
                <code className="text-xs font-mono text-text-faint">
                  {c.name}
                </code>
              </div>
              <p className="text-xs text-text-muted mt-0.5">
                Actual:{" "}
                <span className="text-text font-medium">
                  {formatCriterionValue(c.name, c.actual)}
                </span>{" "}
                · Required:{" "}
                <span className="text-text">
                  {formatCriterionValue(c.name, c.threshold)}
                </span>
                {c.reason ? ` · ${c.reason}` : ""}
              </p>
            </div>
          </li>
        ))}
      </ul>
    </Card>
  );
}
