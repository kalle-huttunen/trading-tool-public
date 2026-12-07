import {
  Activity as ActivityIcon,
  ArrowDownRight,
  ArrowUpRight,
  CheckCircle2,
  type LucideIcon,
} from "lucide-react";
import { useState } from "react";
import { Badge } from "../../Badge";
import { Card } from "../../Card";
import { useStrategyActivity } from "../../../api/hooks/useStrategyActivity";
import type { ActivityKind, StrategyActivityItem } from "../../../types/strategies";
import { formatPrice, formatQty, formatUtcTimestamp } from "../../../lib/format";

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

function formatSignalTarget(detail: Record<string, unknown>): string {
  const parts: string[] = [];
  if (detail["mode"]) parts.push(`mode ${String(detail["mode"])}`);
  if (detail["target"] !== undefined && detail["target"] !== null) {
    parts.push(`target ${formatQty(String(detail["target"]))}`);
  }
  if (detail["asof"]) parts.push(`as of ${String(detail["asof"])}`);
  return parts.join(" · ");
}

function detailLine(item: StrategyActivityItem): string {
  if (item.kind === "order") {
    const parts = [
      item.detail["id"] !== undefined ? `order #${String(item.detail["id"])}` : null,
      item.detail["order_type"] ? String(item.detail["order_type"]) : null,
      item.detail["status"] ? `status ${String(item.detail["status"])}` : null,
      item.detail["mode"] ? String(item.detail["mode"]) : null,
    ].filter(Boolean);
    return parts.join(" · ");
  }
  if (item.kind === "signal") {
    return formatSignalTarget(item.detail);
  }
  const currency = String(item.detail["currency"] ?? "USD");
  const priceTxt =
    item.detail["price"] !== undefined
      ? `price ${formatPrice(String(item.detail["price"]), currency)}`
      : null;
  const feeTxt =
    item.detail["fee"] !== undefined
      ? `fee ${formatPrice(String(item.detail["fee"]), currency)}`
      : null;
  const orderTxt =
    item.detail["order_id"] !== undefined
      ? `order #${String(item.detail["order_id"])}`
      : null;
  return [orderTxt, priceTxt, feeTxt].filter(Boolean).join(" · ");
}

export function ActivityTab({ name }: ActivityTabProps) {
  const { data, isLoading, isError } = useStrategyActivity(name);
  const [filter, setFilter] = useState<ActivityKind | "all">("all");
  const [expandedIdx, setExpandedIdx] = useState<number | null>(null);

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

  const counts = {
    all: data.length,
    signal: data.filter((x) => x.kind === "signal").length,
    order: data.filter((x) => x.kind === "order").length,
    fill: data.filter((x) => x.kind === "fill").length,
  };

  const visible =
    filter === "all" ? data : data.filter((item) => item.kind === filter);

  const filterControls = (
    <div className="inline-flex rounded-md border border-border-subtle bg-surface-raised text-xs">
      {(
        [
          { id: "all", label: `All (${counts.all})` },
          { id: "signal", label: `Signals (${counts.signal})` },
          { id: "order", label: `Orders (${counts.order})` },
          { id: "fill", label: `Fills (${counts.fill})` },
        ] as const
      ).map((opt) => (
        <button
          key={opt.id}
          type="button"
          onClick={() => setFilter(opt.id)}
          className={
            "px-2.5 py-1 first:rounded-l-md last:rounded-r-md transition-colors " +
            (filter === opt.id
              ? "bg-accent text-accent-fg font-medium"
              : "text-text-muted hover:text-text")
          }
        >
          {opt.label}
        </button>
      ))}
    </div>
  );

  return (
    <Card title="Activity" right={filterControls}>
      {visible.length === 0 ? (
        <p className="text-text-muted text-sm">No activity items for this filter.</p>
      ) : (
        <ul className="space-y-2">
          {visible.map((item, idx) => {
            const Icon = ICONS[item.kind];
            const RenderedIcon =
              item.kind === "order" && item.detail["side"] === "sell"
                ? ArrowDownRight
                : Icon;
            const rawPayload =
              item.kind === "signal" &&
              item.detail["raw"] &&
              typeof item.detail["raw"] === "object" &&
              Object.keys(item.detail["raw"] as Record<string, unknown>).length > 0
                ? (item.detail["raw"] as Record<string, unknown>)
                : null;
            const isExpanded = expandedIdx === idx;

            return (
              <li
                key={`${item.kind}-${item.at}-${idx}`}
                className="flex items-start gap-3 rounded-md border border-border-subtle bg-surface-raised p-3"
              >
                <RenderedIcon
                  size={18}
                  className={`mt-0.5 shrink-0 ${TONES[item.kind]}`}
                />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2 text-sm text-text">
                    <Badge variant="neutral">{item.kind}</Badge>
                    <span className="font-medium">{item.summary}</span>
                    <span className="text-text-faint text-xs ml-auto">
                      {formatUtcTimestamp(item.at)}
                    </span>
                  </div>
                  <div className="mt-1 flex items-center justify-between gap-2 text-xs text-text-muted">
                    <span>{detailLine(item)}</span>
                    {rawPayload ? (
                      <button
                        type="button"
                        onClick={() =>
                          setExpandedIdx(isExpanded ? null : idx)
                        }
                        className="text-accent hover:underline shrink-0"
                      >
                        {isExpanded ? "Hide metadata" : "Show metadata"}
                      </button>
                    ) : null}
                  </div>
                  {rawPayload && isExpanded ? (
                    <dl className="mt-2 grid grid-cols-2 sm:grid-cols-3 gap-x-3 gap-y-1 rounded border border-border-subtle bg-surface p-2 text-xs">
                      {Object.entries(rawPayload).map(([k, v]) => (
                        <div key={k} className="truncate">
                          <dt className="inline text-text-faint">{k}: </dt>
                          <dd className="inline text-text font-mono">
                            {typeof v === "object" ? JSON.stringify(v) : String(v)}
                          </dd>
                        </div>
                      ))}
                    </dl>
                  ) : null}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}
