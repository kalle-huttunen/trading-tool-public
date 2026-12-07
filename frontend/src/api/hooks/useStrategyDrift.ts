import { useQuery } from "@tanstack/react-query";
import { fetchStrategyDrift } from "../strategies";

export function useStrategyDrift(name: string, enabled: boolean) {
  return useQuery({
    queryKey: ["strategies", name, "drift"],
    queryFn: () => fetchStrategyDrift(name),
    enabled: Boolean(name) && enabled,
  });
}
