import { apiFetch } from "./_base";
import type { DashboardSummary } from "../types/dashboard";

export async function fetchDashboardSummary(days = 30): Promise<DashboardSummary> {
  return apiFetch<DashboardSummary>(`/dashboard/summary?days=${days}`);
}
