import { useQuery } from "@tanstack/react-query";
import { fetchStrategyQuarantines } from "../quarantines";

export function useStrategyQuarantines(strategyName: string) {
  return useQuery({
    queryKey: ["strategies", strategyName, "quarantines"],
    queryFn: () => fetchStrategyQuarantines(strategyName),
    enabled: Boolean(strategyName),
  });
}
