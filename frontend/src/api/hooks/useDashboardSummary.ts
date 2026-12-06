import { useQuery } from "@tanstack/react-query";
import { fetchDashboardSummary } from "../dashboard";

export function useDashboardSummary(days: number = 30) {
  return useQuery({
    queryKey: ["dashboard", "summary", days],
    queryFn: () => fetchDashboardSummary(days),
    refetchInterval: 60_000,
  });
}
