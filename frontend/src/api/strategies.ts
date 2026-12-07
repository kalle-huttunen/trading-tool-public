import { apiFetch } from "./_base";
import type {
  StrategyActivityItem,
  StrategyCriteriaResponse,
  StrategyDetail,
  StrategyDriftResponse,
  StrategyEquityOverlay,
  StrategyListItem,
  StrategyPositionRow,
} from "../types/strategies";

export async function fetchStrategies(): Promise<StrategyListItem[]> {
  return apiFetch<StrategyListItem[]>("/strategies");
}

export async function fetchStrategyDetail(name: string): Promise<StrategyDetail> {
  return apiFetch<StrategyDetail>(`/strategies/${encodeURIComponent(name)}`);
}

export async function fetchStrategyEquity(
  name: string,
): Promise<StrategyEquityOverlay> {
  return apiFetch<StrategyEquityOverlay>(
    `/strategies/${encodeURIComponent(name)}/equity`,
  );
}

export async function fetchStrategyDrift(
  name: string,
): Promise<StrategyDriftResponse> {
  return apiFetch<StrategyDriftResponse>(
    `/strategies/${encodeURIComponent(name)}/drift`,
  );
}

export async function fetchStrategyPositions(
  name: string,
): Promise<StrategyPositionRow[]> {
  return apiFetch<StrategyPositionRow[]>(
    `/strategies/${encodeURIComponent(name)}/positions`,
  );
}

export async function fetchStrategyActivity(
  name: string,
): Promise<StrategyActivityItem[]> {
  return apiFetch<StrategyActivityItem[]>(
    `/strategies/${encodeURIComponent(name)}/activity`,
  );
}

export async function fetchStrategyCriteria(
  name: string,
): Promise<StrategyCriteriaResponse> {
  return apiFetch<StrategyCriteriaResponse>(
    `/strategies/${encodeURIComponent(name)}/criteria`,
  );
}

export async function postHaltStrategy(
  name: string,
  body: { reason: string; by: string },
): Promise<void> {
  await apiFetch<null>(`/strategies/${encodeURIComponent(name)}/halt`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function postUnhaltStrategy(
  name: string,
  body: { by: string },
): Promise<void> {
  await apiFetch<null>(`/strategies/${encodeURIComponent(name)}/unhalt`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}
