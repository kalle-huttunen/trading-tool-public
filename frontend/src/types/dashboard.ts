export type AlertKind = "strategy_halted" | "system_kill_engaged" | "news_action" | "ticker_quarantined";
export type StrategyMode = "paper" | "live";
export type StrategyStatus = "enabled" | "halted" | "draft";

export interface DashboardEquityPoint {
  asof: string;
  equity_live: string;
  equity_paper: string;
  cash_live: string;
  cash_paper: string;
}

export interface DashboardTotals {
  total_equity: string;
  total_equity_live: string;
  total_equity_paper: string;
  total_cash: string;
  total_cash_live: string;
  total_cash_paper: string;
  pnl_today_live: string;
  pnl_30d: string;
  max_drawdown_30d: number;
}

export interface StrategyCard {
  name: string;
  mode: StrategyMode;
  status: StrategyStatus;
  market: string;
  capital_allocated: string;
  capital_currency: string;
  cash: string | null;
  equity: string | null;
  pnl_today: string | null;
  pnl_30d: string | null;
  drawdown: number | null;
  sparkline: number[];
  is_paper_twin?: boolean;
  halted_reason?: string | null;
}

export interface DashboardAlert {
  kind: AlertKind;
  title: string;
  detail: string;
  strategy_name: string | null;
  url: string;
}

export interface DashboardSummary {
  asof: string;
  window_days?: number;
  currency?: string;
  fx_converted: boolean;
  totals: DashboardTotals;
  equity_curve: DashboardEquityPoint[];
  strategies: StrategyCard[];
  alerts: DashboardAlert[];
}
