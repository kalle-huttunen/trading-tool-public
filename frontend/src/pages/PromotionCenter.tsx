import { useState } from "react";
import { Link } from "react-router-dom";
import { Badge } from "../components/Badge";
import { Button } from "../components/Button";
import { Card } from "../components/Card";
import { CandidateCard } from "../components/promotion/CandidateCard";
import { PromoteModal } from "../components/promotion/PromoteModal";
import { PromotionLog } from "../components/promotion/PromotionLog";
import { DemoteModal } from "../components/strategies/DemoteModal";
import {
  usePromotionCandidates,
  usePromotionLog,
} from "../api/hooks/usePromotion";
import { useStrategies } from "../api/hooks/useStrategies";
import type { PromotionCandidate } from "../types/promotion";
import { formatMoney, formatSignedMoney, pnlToneClass } from "../lib/format";

export default function PromotionCenter() {
  const candidates = usePromotionCandidates();
  const log = usePromotionLog();
  const strategies = useStrategies();
  const [active, setActive] = useState<PromotionCandidate | null>(null);
  const [demotingName, setDemotingName] = useState<string | null>(null);

  const liveStrategies = (strategies.data ?? []).filter(
    (s) => s.mode === "live",
  );
  const eligibleCandidates = (candidates.data ?? []).filter(
    (c) => !c.name.endsWith("_paper_twin"),
  );

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold text-text">Promotion Center</h1>

      {liveStrategies.length > 0 ? (
        <section className="space-y-3">
          <h2 className="text-sm font-medium text-text-muted">
            Active live strategies
          </h2>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
            {liveStrategies.map((s) => (
              <Card key={s.name}>
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <Link
                      to={`/strategies/${encodeURIComponent(s.name)}`}
                      className="font-semibold text-text hover:text-accent truncate"
                    >
                      {s.name}
                    </Link>
                    <Badge variant="ok">live</Badge>
                    {s.status === "halted" ? (
                      <Badge variant="error">halted</Badge>
                    ) : null}
                  </div>
                  <Button
                    variant="secondary"
                    onClick={() => setDemotingName(s.name)}
                  >
                    Demote to paper
                  </Button>
                </div>
                <dl className="mt-3 grid grid-cols-3 gap-2 text-xs">
                  <div>
                    <dt className="text-text-faint">Allocated</dt>
                    <dd className="text-text font-medium mt-0.5">
                      {formatMoney(s.capital_allocated, s.capital_currency)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-text-faint">Current equity</dt>
                    <dd className="text-text font-medium mt-0.5">
                      {formatMoney(s.equity, s.capital_currency)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-text-faint">All-time P&amp;L</dt>
                    <dd
                      className={`font-medium mt-0.5 ${pnlToneClass(s.pnl_all_time)}`}
                    >
                      {formatSignedMoney(s.pnl_all_time, s.capital_currency)}
                    </dd>
                  </div>
                </dl>
              </Card>
            ))}
          </div>
        </section>
      ) : null}

      <section className="space-y-3">
        <h2 className="text-sm font-medium text-text-muted">
          Paper candidates
        </h2>
        {candidates.isLoading ? (
          <p className="text-text-muted text-sm">Loading…</p>
        ) : candidates.isError || !candidates.data ? (
          <Card title="Failed to load candidates">
            <p className="text-text-muted text-sm">
              {(candidates.error as Error)?.message ?? "Unknown error"}
            </p>
          </Card>
        ) : eligibleCandidates.length === 0 ? (
          <p className="text-text-muted text-sm">
            No paper strategies eligible for promotion.
          </p>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
            {eligibleCandidates.map((c) => (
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
      <DemoteModal
        strategyName={demotingName ?? ""}
        open={demotingName !== null}
        onClose={() => setDemotingName(null)}
      />
    </div>
  );
}
