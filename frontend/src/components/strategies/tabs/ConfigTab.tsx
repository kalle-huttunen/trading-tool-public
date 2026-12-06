import { Card } from "../../Card";

interface ConfigTabProps {
  config: Record<string, unknown>;
  criteria: Record<string, unknown>;
}

function pretty(obj: Record<string, unknown>): string {
  return JSON.stringify(obj, null, 2);
}

export function ConfigTab({ config, criteria }: ConfigTabProps) {
  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
      <Card title="Config (read-only)">
        <pre className="text-xs text-text-muted overflow-x-auto whitespace-pre">
          {pretty(config)}
        </pre>
      </Card>
      <Card title="Promotion criteria thresholds">
        <pre className="text-xs text-text-muted overflow-x-auto whitespace-pre">
          {pretty(criteria)}
        </pre>
      </Card>
    </div>
  );
}
