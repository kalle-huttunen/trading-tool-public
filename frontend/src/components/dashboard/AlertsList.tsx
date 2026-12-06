import { AlertTriangle, Ban, Newspaper, Pause, ShieldAlert, type LucideIcon } from "lucide-react";
import type { DashboardAlert } from "../../types/dashboard";

interface AlertsListProps {
  alerts: DashboardAlert[];
}

const ICONS: Record<DashboardAlert["kind"], LucideIcon> = {
  strategy_halted: Pause,
  system_kill_engaged: ShieldAlert,
  news_action: Newspaper,
  ticker_quarantined: Ban,
};

const TONES: Record<DashboardAlert["kind"], string> = {
  strategy_halted: "text-warning",
  system_kill_engaged: "text-negative",
  news_action: "text-warning",
  ticker_quarantined: "text-warning",
};

export function AlertsList({ alerts }: AlertsListProps) {
  if (alerts.length === 0) {
    return (
      <div className="flex items-center gap-2 text-text-muted text-sm">
        <AlertTriangle size={16} className="text-text-faint" />
        No active alerts.
      </div>
    );
  }
  return (
    <ul className="space-y-2">
      {alerts.map((a, idx) => {
        const Icon = ICONS[a.kind];
        return (
          <li
            key={`${a.kind}-${a.strategy_name ?? "system"}-${idx}`}
            className="flex items-start gap-3 rounded-md border border-border-subtle bg-surface-raised p-3"
          >
            <Icon size={18} className={`mt-0.5 ${TONES[a.kind]}`} />
            <div>
              <p className="text-sm font-medium text-text">{a.title}</p>
              <p className="text-xs text-text-muted">{a.detail}</p>
              {a.url ? (
                <p className="text-xs">
                  <a
                    href={a.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-accent hover:underline"
                  >
                    Open article ↗
                  </a>
                </p>
              ) : null}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
