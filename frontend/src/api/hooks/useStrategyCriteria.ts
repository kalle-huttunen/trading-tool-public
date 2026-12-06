import { useQuery } from "@tanstack/react-query";
import { fetchStrategyCriteria } from "../strategies";

export function useStrategyCriteria(name: string) {
  return useQuery({
    queryKey: ["strategies", name, "criteria"],
    queryFn: () => fetchStrategyCriteria(name),
    enabled: Boolean(name),
  });
}
