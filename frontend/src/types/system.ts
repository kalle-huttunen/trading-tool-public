export interface UniverseEntry {
  ticker: string;
  last_ingest_at: string | null;
  bar_count: number;
  used_by: string[];
  allow_remove: boolean;
}

export interface UniverseResponse {
  market: string;
  tickers: UniverseEntry[];
}

export interface MarketRow {
  code: string;
  currency: string;
  calendar: string;
  timezone: string;
  broker_binding: string;
  last_ingest_at: string | null;
  last_seen_at: string | null;
  broker_reachable: boolean | null;
  broker_status: string | null;
  fx_rate_to_reporting: string | null;
}

export type EffectiveSource = "env" | "system_settings";

export interface SettingValue {
  key: string;
  value: string;
  sensitive: boolean;
  writable: boolean;
  effective_source: EffectiveSource;
  updated_by: string | null;
  updated_at: string | null;
}

export interface SettingsResponse {
  values: SettingValue[];
}

// --- Write path (spec 2026-05-16) ---

export interface SettingHistoryEntry {
  id: number;
  key: string;
  old_value: Record<string, unknown> | null;
  new_value: Record<string, unknown>;
  changed_at: string;
  changed_by: string;
  reason: string;
}

export interface SettingsHistoryResponse {
  entries: SettingHistoryEntry[];
}

export interface UpdateSettingRequest {
  value: boolean | number;
  changed_by: string;
  reason: string;
}

export interface UpdateSettingResponse {
  setting: SettingValue;
  history_entry: SettingHistoryEntry;
  warning: string | null;
}

// --- Universe write-path types (spec 2026-05-16) ---

export interface UniverseHistoryEntry {
  id: number;
  market_code: string;
  ticker: string;
  action: "add" | "remove";
  changed_at: string;
  changed_by: string;
  reason: string;
}

export interface AddTickerRequest {
  ticker: string;
  changed_by: string;
  reason: string;
}

export interface RemoveTickerRequest {
  changed_by: string;
  reason: string;
}

export interface AddTickerResponse {
  ticker: UniverseEntry;
  history_entry: UniverseHistoryEntry;
}

export interface RemoveTickerResponse {
  ticker_removed: string;
  history_entry: UniverseHistoryEntry;
}

export interface UniverseHistoryResponse {
  entries: UniverseHistoryEntry[];
}
