import { useState } from "react";
import { Button } from "../Button";
import {
  useHaltStrategy,
  useUnhaltStrategy,
} from "../../api/hooks/useStrategyMutations";

interface HaltButtonProps {
  strategyName: string;
  isHalted: boolean;
}

const OPERATOR = "ui-operator";

export function HaltButton({ strategyName, isHalted }: HaltButtonProps) {
  const halt = useHaltStrategy(strategyName);
  const unhalt = useUnhaltStrategy(strategyName);
  const [reason, setReason] = useState("operator action");

  if (isHalted) {
    return (
      <Button
        variant="secondary"
        disabled={unhalt.isPending}
        onClick={() => unhalt.mutate({ by: OPERATOR })}
      >
        {unhalt.isPending ? "Unhalting…" : "Unhalt"}
      </Button>
    );
  }
  return (
    <div className="flex items-center gap-2">
      <input
        value={reason}
        onChange={(e) => setReason(e.target.value)}
        className="rounded-md border border-border-subtle bg-surface-raised px-2 py-1 text-sm text-text w-48"
        placeholder="reason"
      />
      <Button
        variant="danger"
        disabled={halt.isPending}
        onClick={() => halt.mutate({ reason, by: OPERATOR })}
      >
        {halt.isPending ? "Halting…" : "Halt"}
      </Button>
    </div>
  );
}
