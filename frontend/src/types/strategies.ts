export type StrategyMode = "paper" | "live";
export type StrategyStatus = "enabled" | "halted" | "draft";
export type ActivityKind = "signal" | "order" | "fill";

export interface StrategyListItem {
  name: string;
  mode: StrategyMode;
  status: StrategyStatus;
  markets: string[];
  capital_allocated: string;
  capital_currency: string;
  equity: string | null;
  pnl_today: string | null;
  pnl_all_time: string | null;
  sharpe: number | null;
  max_drawdown: number | null;
  last_signal_at: string | null;
  is_paper_twin?: boolean;
  halted_reason?: string | null;
}

export interface StrategyDetail {
  name: string;
  mode: StrategyMode;
  status: StrategyStatus;
  markets: string[];
  capital_allocated: string;
  capital_currency: string;
  cash_balance?: string | null;
  equity?: string | null;
  pnl_today?: string | null;
  pnl_all_time?: string | null;
  sharpe?: number | null;
  max_drawdown?: number | null;
  halted_reason?: string | null;
  halted_by?: string | null;
  halted_at?: string | null;
  is_paper_twin?: boolean;
  config: Record<string, unknown>;
  promotion_criteria: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface StrategyEquityRow {
  asof: string;
  equity: string;
  drawdown: number;
}

export interface StrategyEquityOverlay {
  mode?: StrategyMode;
  live: StrategyEquityRow[];
  paper: StrategyEquityRow[];
}

export interface StrategyDriftResponse {
  live_strategy_name: string;
  twin_strategy_name: string;
  asof: string;
  signal_match_pct: number;
  max_fill_price_diff_bps: number;
  pnl_gap_pct: number;
}

export interface StrategyPositionRow {
  market: string;
  ticker: string;
  qty: string;
  avg_cost: string;
  last_price: string | null;
  market_value: string | null;
  currency: string;
}

export interface StrategyActivityItem {
  kind: ActivityKind;
  at: string;
  asof: string | null;
  summary: string;
  detail: Record<string, unknown>;
}

export interface StrategyCriterionResult {
  name: string;
  threshold: number;
  actual: number | null;
  passed: boolean;
  reason: string | null;
}

export interface StrategyCriteriaResponse {
  strategy_name: string;
  evaluated_at_asof: string;
  all_passed: boolean;
  criteria: StrategyCriterionResult[];
}
