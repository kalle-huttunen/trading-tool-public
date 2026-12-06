import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  fetchBacktestDetail,
  fetchBacktests,
  postRunBacktest,
} from "../backtests";
import type { RunBacktestRequest } from "../../types/backtests";

export function useBacktests(strategyName?: string) {
  return useQuery({
    queryKey: ["backtests", { strategyName: strategyName ?? null }],
    queryFn: () => fetchBacktests(strategyName),
  });
}

export function useBacktestDetail(id: number | null) {
  return useQuery({
    queryKey: ["backtests", "detail", id],
    queryFn: () => fetchBacktestDetail(id as number),
    enabled: id !== null,
  });
}

export function useRunBacktest() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: RunBacktestRequest) => postRunBacktest(body),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["backtests"] });
    },
  });
}
