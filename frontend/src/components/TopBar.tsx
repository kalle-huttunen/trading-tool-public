import { HealthPill } from "./HealthPill";
import { ThemeToggle } from "./ThemeToggle";
import { useRealtimeStatus } from "../api/realtime";

export function TopBar() {
  const realtime = useRealtimeStatus();
  return (
    <header className="h-14 border-b border-border-subtle bg-surface px-6 flex items-center justify-between">
      <div className="text-text-muted text-sm">Personal-grade systematic trading</div>
      <div className="flex items-center gap-3">
        <HealthPill />
        {realtime === "open" && (
          <span
            className="text-positive text-sm font-medium"
            title="Realtime SSE bus connected"
          >
            · STREAM
          </span>
        )}
        <ThemeToggle />
      </div>
    </header>
  );
}
