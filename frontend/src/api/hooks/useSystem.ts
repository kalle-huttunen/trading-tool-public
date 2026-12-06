import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  fetchMarkets,
  fetchSettings,
  fetchSettingsHistory,
  updateSetting,
  type WritableSettingKey,
} from "../system";
import type {
  UpdateSettingRequest,
} from "../../types/system";

export function useMarkets(probe = false) {
  return useQuery({
    queryKey: ["markets", { probe }],
    queryFn: () => fetchMarkets(probe),
  });
}

export function useSettings() {
  return useQuery({
    queryKey: ["settings"],
    queryFn: fetchSettings,
  });
}

export function useUpdateSetting() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ key, body }: { key: WritableSettingKey; body: UpdateSettingRequest }) =>
      updateSetting(key, body),
    onSuccess: (_data, vars) => {
      qc.invalidateQueries({ queryKey: ["settings"] });
      qc.invalidateQueries({ queryKey: ["settings", "history", vars.key] });
    },
  });
}

export function useSettingsHistory(key?: string, limit?: number) {
  return useQuery({
    queryKey: ["settings", "history", key ?? null, limit ?? 50],
    queryFn: () => fetchSettingsHistory(key, limit),
    enabled: key !== undefined,
  });
}
