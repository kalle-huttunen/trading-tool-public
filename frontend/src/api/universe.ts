import { apiFetch } from "./_base";
import type {
  AddTickerRequest,
  AddTickerResponse,
  RemoveTickerRequest,
  RemoveTickerResponse,
  UniverseHistoryResponse,
  UniverseResponse,
} from "../types/system";

export async function fetchUniverse(market: string): Promise<UniverseResponse> {
  return apiFetch<UniverseResponse>(`/universe/${encodeURIComponent(market)}`);
}

export async function addTicker(
  market: string,
  body: AddTickerRequest,
): Promise<AddTickerResponse> {
  return apiFetch<AddTickerResponse>(
    `/universe/${encodeURIComponent(market)}/tickers`,
    { method: "POST", body: JSON.stringify(body) },
  );
}

export async function removeTicker(
  market: string,
  ticker: string,
  body: RemoveTickerRequest,
): Promise<RemoveTickerResponse> {
  return apiFetch<RemoveTickerResponse>(
    `/universe/${encodeURIComponent(market)}/tickers/${encodeURIComponent(ticker)}`,
    { method: "DELETE", body: JSON.stringify(body) },
  );
}

export async function fetchUniverseHistory(
  market: string,
  limit?: number,
): Promise<UniverseHistoryResponse> {
  const qs = limit !== undefined ? `?limit=${limit}` : "";
  return apiFetch<UniverseHistoryResponse>(
    `/universe/${encodeURIComponent(market)}/history${qs}`,
  );
}
