import { apiFetch } from "./_base";
import type {
  DemoteRequest,
  DemoteResponse,
  PromoteRequest,
  PromotionCandidate,
  PromotionLogEntry,
} from "../types/promotion";

export async function fetchCandidates(): Promise<PromotionCandidate[]> {
  return apiFetch<PromotionCandidate[]>("/promotion/candidates");
}

export async function fetchPromotionLog(): Promise<PromotionLogEntry[]> {
  return apiFetch<PromotionLogEntry[]>("/promotion/log");
}

export async function postPromote(
  name: string,
  body: PromoteRequest,
): Promise<void> {
  await apiFetch<null>(`/promotion/${encodeURIComponent(name)}`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function postDemote(
  name: string,
  body: DemoteRequest,
): Promise<DemoteResponse> {
  return apiFetch<DemoteResponse>(
    `/promotion/${encodeURIComponent(name)}/demote`,
    {
      method: "POST",
      body: JSON.stringify(body),
    },
  );
}
