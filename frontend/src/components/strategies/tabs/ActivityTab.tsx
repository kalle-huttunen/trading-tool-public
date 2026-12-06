import {
  Activity as ActivityIcon,
  ArrowDownRight,
  ArrowUpRight,
  CheckCircle2,
  type LucideIcon,
} from "lucide-react";
import { Card } from "../../Card";
import { useStrategyActivity } from "../../../api/hooks/useStrategyActivity";
import type { StrategyActivityItem } from "../../../types/strategies";

interface ActivityTabProps {
  name: string;
}

const ICONS: Record<StrategyActivityItem["kind"], LucideIcon> = {
  signal: ActivityIcon,
  order: ArrowUpRight,
  fill: CheckCircle2,
};

const TONES: Record<StrategyActivityItem["kind"], string> = {
  signal: "text-text-muted",
  order: "text-accent",
  fill: "text-positive",
};

function detailLine(item: StrategyActivityItem): string {
  if (item.kind === "order") {
    return `id ${String(item.detail["id"])} · ${String(item.detail["order_type"])} · ${String(item.detail["mode"])}`;
  }
  if (item.kind === "signal") {
    const raw = JSON.stringify(item.detail["raw"] ?? {});
    return `${String(item.detail["mode"])} · raw: ${raw}`;
  }
  return `order ${String(item.detail["order_id"])} · fee ${String(item.detail["fee"])} ${String(item.detail["currency"])}`;
}

export function ActivityTab({ name }: ActivityTabProps) {
  const { data, isLoading, isError } = useStrategyActivity(name);
  if (isLoading) return <p className="text-text-muted text-sm">Loading…</p>;
  if (isError || !data) {
    return <p className="text-text-muted text-sm">Failed to load activity.</p>;
  }
  if (data.length === 0) {
    return (
      <Card title="Activity">
        <p className="text-text-muted text-sm">
          No recent signals, orders, or fills.
        </p>
      </Card>
    );
  }
  return (
    <Card title="Activity">
      <ul className="space-y-2">
        {data.map((item, idx) => {
          const Icon = ICONS[item.kind];
          const RenderedIcon =
            item.kind === "order" && item.detail["side"] === "sell"
              ? ArrowDownRight
              : Icon;
          return (
            <li
              key={`${item.kind}-${item.at}-${idx}`}
              className="flex items-start gap-3 rounded-md border border-border-subtle bg-surface-raised p-3"
            >
              <RenderedIcon size={18} className={`mt-0.5 ${TONES[item.kind]}`} />
              <div className="min-w-0">
                <p className="text-sm text-text">
                  <span className="text-text-faint text-xs mr-2">
                    {new Date(item.at)
                      .toISOString()
                      .slice(0, 16)
                      .replace("T", " ")}
                  </span>
                  <span className="font-medium">{item.summary}</span>
                </p>
                <p className="text-xs text-text-muted truncate">
                  {detailLine(item)}
                </p>
              </div>
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
