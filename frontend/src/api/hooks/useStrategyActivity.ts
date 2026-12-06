import { useQuery } from "@tanstack/react-query";
import { fetchStrategyActivity } from "../strategies";

export function useStrategyActivity(name: string) {
  return useQuery({
    queryKey: ["strategies", name, "activity"],
    queryFn: () => fetchStrategyActivity(name),
    enabled: Boolean(name),
  });
}
