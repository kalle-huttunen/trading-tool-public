import type { StrategyCriteriaResponse } from "./strategies";

export interface PromotionCandidate {
  name: string;
  markets: string[];
  capital_allocated: string;
  capital_currency: string;
  pnl_30d: string | null;
  pnl_all_time: string | null;
  criteria: StrategyCriteriaResponse;
}

export interface PromoteRequest {
  capital_eur: string;
  by: string;
  force: boolean;
}

export interface DemoteRequest {
  by: string;
  reason: string;
  close_positions?: boolean;
}

export interface DemoteResponse {
  positions_closed: number;
}

export interface PromotionLogEntry {
  id: number;
  strategy_name: string;
  from_mode: string;
  to_mode: string;
  capital: string;
  capital_currency: string;
  performed_by: string;
  at: string;
}
