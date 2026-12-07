import { Menu, ShieldAlert } from "lucide-react";
import { Link } from "react-router-dom";
import { Badge } from "./Badge";
import { HealthPill } from "./HealthPill";
import { ThemeToggle } from "./ThemeToggle";
import { useRealtimeStatus } from "../api/realtime";
import { useHealth } from "../api/hooks/useHealth";

interface TopBarProps {
  onToggleSidebar?: () => void;
}

function ExecutionModePill() {
  const { data } = useHealth();
  if (!data) return null;
  if (data.live_kill_engaged) {
    return (
      <Link
        to="/settings"
        title={
          data.live_kill_reason
            ? `Kill switch engaged: ${data.live_kill_reason}`
            : "System live kill switch engaged. Click to inspect on Settings."
        }
      >
        <Badge variant="error">
          <ShieldAlert size={12} />
          KILL SWITCH ENGAGED
        </Badge>
      </Link>
    );
  }
  if (data.live_trading_enabled) {
    return (
      <Link to="/settings" title="Live broker order submission is enabled">
        <Badge variant="warn">LIVE TRADING ARMED</Badge>
      </Link>
    );
  }
  return (
    <Link
      to="/settings"
      title="LIVE_TRADING_ENABLED is false; live orders are blocked at the pre-trade gate"
    >
      <Badge variant="neutral">PAPER GATE (live orders off)</Badge>
    </Link>
  );
}

function StreamStatusPill() {
  const realtime = useRealtimeStatus();
  if (realtime === "open") {
    return (
      <span
        className="text-positive text-xs font-medium"
        title="Realtime SSE bus connected"
      >
        · STREAM
      </span>
    );
  }
  if (realtime === "connecting") {
    return (
      <span
        className="text-text-muted text-xs font-medium"
        title="Connecting to realtime SSE bus"
      >
        · CONNECTING…
      </span>
    );
  }
  return (
    <Badge variant="warn">
      <span title="Realtime SSE stream disconnected; displayed data may be stale">
        STREAM OFFLINE
      </span>
    </Badge>
  );
}

export function TopBar({ onToggleSidebar }: TopBarProps) {
  return (
    <header className="h-14 border-b border-border-subtle bg-surface px-4 sm:px-6 flex items-center justify-between gap-3 shrink-0">
      <div className="flex items-center gap-3 min-w-0">
        {onToggleSidebar ? (
          <button
            type="button"
            onClick={onToggleSidebar}
            aria-label="Toggle navigation menu"
            className="md:hidden rounded-md border border-border-subtle bg-surface-raised p-1.5 text-text-muted hover:text-text"
          >
            <Menu size={16} />
          </button>
        ) : null}
        <ExecutionModePill />
      </div>
      <div className="flex items-center gap-2.5 shrink-0">
        <HealthPill />
        <StreamStatusPill />
        <ThemeToggle />
      </div>
    </header>
  );
}
