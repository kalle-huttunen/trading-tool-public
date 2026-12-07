import { Check, X } from "lucide-react";
import type { PromotionCandidate } from "../../types/promotion";
import { Badge } from "../Badge";
import { Button } from "../Button";
import { Card } from "../Card";
import {
  formatCriterionName,
  formatCriterionValue,
  formatMoney,
  formatSignedMoney,
  pnlToneClass,
} from "../../lib/format";

interface CandidateCardProps {
  candidate: PromotionCandidate;
  onPromote: (candidate: PromotionCandidate) => void;
}

export function CandidateCard({ candidate, onPromote }: CandidateCardProps) {
  const passing = candidate.criteria.all_passed;
  return (
    <Card>
      <div className="flex items-center justify-between gap-2 mb-2">
        <div className="flex items-center gap-2 min-w-0">
          <h3 className="font-semibold text-text truncate" title={candidate.name}>
            {candidate.name}
          </h3>
          <Badge variant={passing ? "ok" : "warn"}>
            {passing ? "ready" : "not ready"}
          </Badge>
        </div>
        <Button
          variant={passing ? "primary" : "secondary"}
          onClick={() => onPromote(candidate)}
        >
          Promote to Live
        </Button>
      </div>

      <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-sm mb-3">
        <dt className="text-text-faint">Markets</dt>
        <dd className="text-right text-text">
          {candidate.markets.join(", ") || "—"}
        </dd>
        <dt className="text-text-faint">Capital allocated</dt>
        <dd className="text-right text-text">
          {formatMoney(candidate.capital_allocated, candidate.capital_currency)}
        </dd>
        <dt className="text-text-faint">P&amp;L 30d (paper)</dt>
        <dd className={`text-right ${pnlToneClass(candidate.pnl_30d)}`}>
          {formatSignedMoney(candidate.pnl_30d, candidate.capital_currency)}
        </dd>
        <dt className="text-text-faint">P&amp;L all-time (paper)</dt>
        <dd className={`text-right ${pnlToneClass(candidate.pnl_all_time)}`}>
          {formatSignedMoney(candidate.pnl_all_time, candidate.capital_currency)}
        </dd>
      </dl>

      <ul className="space-y-1.5">
        {candidate.criteria.criteria.map((c) => (
          <li key={c.name} className="flex items-start gap-2 text-sm">
            {c.passed ? (
              <Check size={16} className="mt-0.5 text-positive flex-shrink-0" />
            ) : (
              <X size={16} className="mt-0.5 text-negative flex-shrink-0" />
            )}
            <div className="flex-1 min-w-0">
              <span className="text-text">{formatCriterionName(c.name)}</span>
              <span className="text-text-faint text-xs ml-2">
                actual {formatCriterionValue(c.name, c.actual)} · required{" "}
                {formatCriterionValue(c.name, c.threshold)}
              </span>
              {c.reason ? (
                <p className="text-xs text-text-faint mt-0.5">{c.reason}</p>
              ) : null}
            </div>
          </li>
        ))}
      </ul>
    </Card>
  );
}
