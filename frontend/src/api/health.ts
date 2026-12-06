import { apiFetch } from "./_base";
import type { HealthResponse } from "../types/health";

export async function fetchHealth(): Promise<HealthResponse> {
  return apiFetch<HealthResponse>("/health");
}
