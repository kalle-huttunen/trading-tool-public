import { Lock } from "lucide-react";
import { Card } from "../Card";
import type { SettingValue } from "../../types/system";

type Props = { values: SettingValue[] };

export function SettingsReadOnlyTable({ values }: Props) {
  const rows = values.filter((v) => !v.writable);
  return (
    <Card title="Environment values">
      <div className="overflow-x-auto">
        <table className="min-w-full text-sm">
          <thead className="text-text-muted">
            <tr>
              <th className="text-left px-3 py-2 font-medium">Key</th>
              <th className="text-left px-3 py-2 font-medium">Value</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.key} className="border-t border-border-subtle">
                <td className="px-3 py-2 text-text font-mono">{r.key}</td>
                <td className="px-3 py-2 text-text-muted font-mono">
                  <div className="flex items-center gap-2">
                    {r.sensitive ? (
                      <Lock size={12} className="text-text-faint" />
                    ) : null}
                    <span>{r.value}</span>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
