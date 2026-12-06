import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  addTicker,
  fetchUniverse,
  fetchUniverseHistory,
  removeTicker,
} from "../universe";
import type {
  AddTickerRequest,
  RemoveTickerRequest,
} from "../../types/system";

export function useUniverse(market: string) {
  return useQuery({
    queryKey: ["universe", market],
    queryFn: () => fetchUniverse(market),
    enabled: Boolean(market),
  });
}

export function useUniverseHistory(market: string, enabled: boolean) {
  return useQuery({
    queryKey: ["universe", market, "history"],
    queryFn: () => fetchUniverseHistory(market, 50),
    enabled: enabled && Boolean(market),
  });
}

export function useAddTicker(market: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: AddTickerRequest) => addTicker(market, body),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["universe", market] });
      qc.invalidateQueries({ queryKey: ["universe", market, "history"] });
    },
  });
}

export function useRemoveTicker(market: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ ticker, body }: { ticker: string; body: RemoveTickerRequest }) =>
      removeTicker(market, ticker, body),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["universe", market] });
      qc.invalidateQueries({ queryKey: ["universe", market, "history"] });
    },
  });
}
