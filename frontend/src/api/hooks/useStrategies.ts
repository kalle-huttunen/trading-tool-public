import { useQuery } from "@tanstack/react-query";
import { fetchStrategies } from "../strategies";

export function useStrategies() {
  return useQuery({
    queryKey: ["strategies"],
    queryFn: fetchStrategies,
    refetchInterval: 60_000,
  });
}
