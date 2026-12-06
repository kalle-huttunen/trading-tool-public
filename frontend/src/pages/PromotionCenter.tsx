import { useState } from "react";
import { Card } from "../components/Card";
import { CandidateCard } from "../components/promotion/CandidateCard";
import { PromoteModal } from "../components/promotion/PromoteModal";
import { PromotionLog } from "../components/promotion/PromotionLog";
import {
  usePromotionCandidates,
  usePromotionLog,
} from "../api/hooks/usePromotion";
import type { PromotionCandidate } from "../types/promotion";

export default function PromotionCenter() {
  const candidates = usePromotionCandidates();
  const log = usePromotionLog();
  const [active, setActive] = useState<PromotionCandidate | null>(null);

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold text-text">Promotion Center</h1>

      <section className="space-y-3">
        <h2 className="text-sm font-medium text-text-muted">Candidates</h2>
        {candidates.isLoading ? (
          <p className="text-text-muted text-sm">Loading…</p>
        ) : candidates.isError || !candidates.data ? (
          <Card title="Failed to load candidates">
            <p className="text-text-muted text-sm">
              {(candidates.error as Error)?.message ?? "Unknown error"}
            </p>
          </Card>
        ) : candidates.data.length === 0 ? (
          <p className="text-text-muted text-sm">
            No paper strategies eligible for promotion.
          </p>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
            {candidates.data.map((c) => (
              <CandidateCard
                key={c.name}
                candidate={c}
                onPromote={setActive}
              />
            ))}
          </div>
        )}
      </section>

      <section className="space-y-3">
        <h2 className="text-sm font-medium text-text-muted">History</h2>
        {log.isLoading ? (
          <p className="text-text-muted text-sm">Loading…</p>
        ) : log.isError || !log.data ? (
          <Card title="Failed to load history">
            <p className="text-text-muted text-sm">
              {(log.error as Error)?.message ?? "Unknown error"}
            </p>
          </Card>
        ) : (
          <PromotionLog entries={log.data} />
        )}
      </section>

      <PromoteModal candidate={active} onClose={() => setActive(null)} />
    </div>
  );
}
