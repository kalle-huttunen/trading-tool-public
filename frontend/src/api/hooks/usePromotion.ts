import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  fetchCandidates,
  fetchPromotionLog,
  postDemote,
  postPromote,
} from "../promotion";
import type { DemoteRequest, PromoteRequest } from "../../types/promotion";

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
      client.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
}

export function useDemote(name: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: DemoteRequest) => postDemote(name, body),
    onSuccess: () => {
      client.invalidateQueries({ queryKey: ["promotion"] });
      client.invalidateQueries({ queryKey: ["strategies"] });
      client.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
}
