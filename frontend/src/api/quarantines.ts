import { apiFetch } from "./_base";
import type { QuarantineListResponse } from "../types/quarantines";

export async function fetchStrategyQuarantines(
  strategyName: string,
): Promise<QuarantineListResponse> {
  return apiFetch<QuarantineListResponse>(
    `/strategies/${encodeURIComponent(strategyName)}/quarantines`,
  );
}
