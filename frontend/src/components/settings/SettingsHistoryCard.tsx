import { useState } from "react";

import { useSettingsHistory } from "../../api/hooks/useSystem";
import { Card } from "../Card";
import type { WritableSettingKey } from "../../api/system";
import { formatUtcTimestamp } from "../../lib/format";

type Props = {
  settingKey: WritableSettingKey;
  label: string;
};

function fmtValue(v: Record<string, unknown> | null): string {
  if (v === null) return "—";
  if ("enabled" in v) return String(v.enabled);
  if ("engaged" in v) return String(v.engaged);
  if ("max" in v) return String(v.max);
  return JSON.stringify(v);
}

export function SettingsHistoryCard({ settingKey, label }: Props) {
  const [open, setOpen] = useState(false);
  const query = useSettingsHistory(open ? settingKey : undefined, 50);
  const entries = open ? (query.data?.entries ?? []) : [];

  return (
    <Card>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between text-sm font-semibold text-text"
        aria-expanded={open}
        aria-label={`${label}: history`}
      >
        <span>{label}: history</span>
        <span aria-hidden="true" className="text-text-muted text-xs">
          {open ? "▾" : "▸"}
        </span>
      </button>

      {open && (
        <div className="mt-3">
          {query.isLoading && (
            <p className="text-sm text-text-muted">Loading…</p>
          )}

          {!query.isLoading && entries.length === 0 && (
            <p className="text-sm text-text-muted">
              No changes yet. The value comes from the environment default.
            </p>
          )}

          {entries.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-text border-collapse">
                <thead>
                  <tr className="border-b border-border-subtle text-text-muted">
                    <th className="pb-1 pr-3 text-left font-medium">
                      When (UTC)
                    </th>
                    <th className="pb-1 pr-3 text-left font-medium">
                      Old → New
                    </th>
                    <th className="pb-1 pr-3 text-left font-medium">By</th>
                    <th className="pb-1 text-left font-medium">Reason</th>
                  </tr>
                </thead>
                <tbody>
                  {entries.map((e) => (
                    <tr
                      key={e.id}
                      className="border-b border-border-subtle last:border-0"
                    >
                      <td className="py-1 pr-3 tabular-nums whitespace-nowrap">
                        {formatUtcTimestamp(e.changed_at)}
                      </td>
                      <td className="py-1 pr-3 whitespace-nowrap">
                        {fmtValue(e.old_value)} → {fmtValue(e.new_value)}
                      </td>
                      <td className="py-1 pr-3 whitespace-nowrap">
                        {e.changed_by}
                      </td>
                      <td className="py-1">{e.reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </Card>
  );
}
