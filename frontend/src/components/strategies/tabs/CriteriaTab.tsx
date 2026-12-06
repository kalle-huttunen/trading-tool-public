import { Check, X } from "lucide-react";
import { Card } from "../../Card";
import { useStrategyCriteria } from "../../../api/hooks/useStrategyCriteria";

interface CriteriaTabProps {
  name: string;
}

function formatActual(actual: number | null): string {
  if (actual === null) return "—";
  return Number(actual).toFixed(3);
}

function formatThreshold(t: number): string {
  return Number(t).toFixed(3);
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
              <Check size={18} className="mt-0.5 text-positive" />
            ) : (
              <X size={18} className="mt-0.5 text-negative" />
            )}
            <div>
              <p className="text-sm font-medium text-text">{c.name}</p>
              <p className="text-xs text-text-muted">
                actual {formatActual(c.actual)} · threshold{" "}
                {formatThreshold(c.threshold)}
                {c.reason ? ` · ${c.reason}` : ""}
              </p>
            </div>
          </li>
        ))}
      </ul>
    </Card>
  );
}
