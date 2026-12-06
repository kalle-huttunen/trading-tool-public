import { apiFetch } from "./_base";
import type {
  BacktestRunDetail,
  BacktestRunSummary,
  RunBacktestRequest,
} from "../types/backtests";

export async function fetchBacktests(
  strategyName?: string,
): Promise<BacktestRunSummary[]> {
  const path = strategyName
    ? `/backtests?strategy_name=${encodeURIComponent(strategyName)}`
    : "/backtests";
  return apiFetch<BacktestRunSummary[]>(path);
}

export async function fetchBacktestDetail(
  id: number,
): Promise<BacktestRunDetail> {
  return apiFetch<BacktestRunDetail>(`/backtests/${id}`);
}

export async function postRunBacktest(
  body: RunBacktestRequest,
): Promise<BacktestRunSummary> {
  return apiFetch<BacktestRunSummary>("/backtests", {
    method: "POST",
    body: JSON.stringify(body),
  });
}
