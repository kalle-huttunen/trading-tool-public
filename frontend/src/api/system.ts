import { apiFetch } from "./_base";
import type {
  MarketRow,
  SettingsHistoryResponse,
  SettingsResponse,
  UpdateSettingRequest,
  UpdateSettingResponse,
} from "../types/system";

export async function fetchMarkets(probe = false): Promise<MarketRow[]> {
  return apiFetch<MarketRow[]>(`/markets${probe ? "?probe=true" : ""}`);
}

export async function fetchSettings(): Promise<SettingsResponse> {
  return apiFetch<SettingsResponse>("/settings");
}

// --- Write path (spec 2026-05-16) ---

export const WRITABLE_SETTING_KEYS = [
  "live_trading_enabled",
  "live_kill_engaged",
  "system_max_live_strategies",
] as const;
export type WritableSettingKey = (typeof WRITABLE_SETTING_KEYS)[number];

export async function updateSetting(
  key: WritableSettingKey,
  body: UpdateSettingRequest,
): Promise<UpdateSettingResponse> {
  return apiFetch<UpdateSettingResponse>(`/settings/${key}`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function fetchSettingsHistory(
  key?: string,
  limit?: number,
): Promise<SettingsHistoryResponse> {
  const params = new URLSearchParams();
  if (key) params.set("key", key);
  if (limit !== undefined) params.set("limit", String(limit));
  const qs = params.toString();
  return apiFetch<SettingsHistoryResponse>(
    `/settings/history${qs ? `?${qs}` : ""}`,
  );
}
