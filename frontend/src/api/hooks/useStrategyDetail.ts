import { useQuery } from "@tanstack/react-query";
import { fetchStrategyDetail } from "../strategies";

export function useStrategyDetail(name: string) {
  return useQuery({
    queryKey: ["strategies", name, "detail"],
    queryFn: () => fetchStrategyDetail(name),
    enabled: Boolean(name),
  });
}
