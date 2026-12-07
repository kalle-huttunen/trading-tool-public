export interface HealthResponse {
  status: string;
  live_trading_enabled: boolean;
  live_kill_engaged?: boolean;
  live_kill_reason?: string | null;
  reporting_currency: string;
  database: string;
}
