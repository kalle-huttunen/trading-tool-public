import { useQuery } from "@tanstack/react-query";
import { fetchStrategyEquity } from "../strategies";

export function useStrategyEquity(name: string) {
  return useQuery({
    queryKey: ["strategies", name, "equity"],
    queryFn: () => fetchStrategyEquity(name),
    enabled: Boolean(name),
  });
}
