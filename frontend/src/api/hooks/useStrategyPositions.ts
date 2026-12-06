import { useQuery } from "@tanstack/react-query";
import { fetchStrategyPositions } from "../strategies";

export function useStrategyPositions(name: string) {
  return useQuery({
    queryKey: ["strategies", name, "positions"],
    queryFn: () => fetchStrategyPositions(name),
    enabled: Boolean(name),
  });
}
