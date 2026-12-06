import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  fetchCandidates,
  fetchPromotionLog,
  postPromote,
} from "../promotion";
import type { PromoteRequest } from "../../types/promotion";

export function usePromotionCandidates() {
  return useQuery({
    queryKey: ["promotion", "candidates"],
    queryFn: fetchCandidates,
    refetchInterval: 60_000,
  });
}

export function usePromotionLog() {
  return useQuery({
    queryKey: ["promotion", "log"],
    queryFn: fetchPromotionLog,
    refetchInterval: 60_000,
  });
}

export function usePromote(name: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: PromoteRequest) => postPromote(name, body),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["promotion"] });
      client.invalidateQueries({ queryKey: ["strategies"] });
      client.invalidateQueries({ queryKey: ["dashboard", "summary"] });
    },
  });
}
