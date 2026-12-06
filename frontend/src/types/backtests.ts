export interface BacktestRunSummary {
  id: number;
  strategy_name: string;
  start_date: string;
  end_date: string;
  initial_equity: string;
  run_at: string;
  total_return: number | null;
  sharpe: number | null;
  max_drawdown: number | null;
}

export interface BacktestEquityPoint {
  asof: string;
  equity: string;
  cash: string;
  pnl_day: string;
  pnl_cum: string;
  drawdown: number;
}

export interface BacktestTrade {
  ticker: string;
  entry_date: string;
  exit_date: string;
  entry_price: string;
  exit_price: string;
  qty: string;
  pnl: string;
  hold_days: number;
}

export interface BacktestRunDetail {
  id: number;
  strategy_name: string;
  start_date: string;
  end_date: string;
  initial_equity: string;
  run_at: string;
  equity_curve: { points: BacktestEquityPoint[] };
  summary: {
    summary: Record<string, string | number>;
    trades: BacktestTrade[];
    by_year: Record<string, Record<string, string | number>>;
    slippage_bps?: number;
    commission_per_share?: string;
  };
}

export interface RunBacktestRequest {
  strategy_name: string;
  start_date: string;
  end_date: string;
  initial_equity: string;
  slippage_bps?: number;
  commission_per_share?: string;
}
