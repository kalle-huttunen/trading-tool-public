import { useHealth } from "../api/hooks/useHealth";
import { Badge } from "./Badge";

export function HealthPill() {
  const { data, isLoading, isError } = useHealth();
  if (isLoading) return <Badge variant="neutral">Health: loading…</Badge>;
  if (isError || !data) return <Badge variant="error">Health: unreachable</Badge>;
  const dbOk = data.database === "ok";
  const variant = data.status === "ok" && dbOk ? "ok" : "warn";
  return (
    <Badge variant={variant}>
      API: {data.status} · DB: {dbOk ? "ok" : "down"}
      {data.live_trading_enabled ? " · LIVE" : ""}
    </Badge>
  );
}
