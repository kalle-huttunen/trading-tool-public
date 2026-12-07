import { useEffect, useState } from "react";

import {
  AcknowledgeModal,
  type AcknowledgeModalVariant,
} from "./AcknowledgeModal";
import { useUpdateSetting } from "../../api/hooks/useSystem";
import { Card } from "../Card";
import { Button } from "../Button";
import type { WritableSettingKey } from "../../api/system";
import { formatUtcTimestamp } from "../../lib/format";

const LS_KEY = "settings.changed_by";

type Props = {
  settingKey: WritableSettingKey;
  kind: "bool" | "int";
  label: string;
  checkboxLabel?: string;
  description: string;
  currentValue: string;
  effectiveSource: "env" | "system_settings";
  updatedBy: string | null;
  updatedAt: string | null;
};

type PendingSubmit = {
  value: boolean | number;
  modal: {
    variant: AcknowledgeModalVariant;
    title: string;
    body: string;
    acknowledgement: string;
  };
};

export function WritableSettingForm({
  settingKey,
  kind,
  label,
  checkboxLabel,
  description,
  currentValue,
  effectiveSource,
  updatedBy,
  updatedAt,
}: Props) {
  const mutation = useUpdateSetting();
  const initialBool = currentValue === "true";
  const initialInt = kind === "int" ? Number(currentValue) : 0;
  const [prevCurrentValue, setPrevCurrentValue] = useState(currentValue);
  const [boolValue, setBoolValue] = useState(initialBool);
  const [intValue, setIntValue] = useState<number>(initialInt);
  const [changedBy, setChangedBy] = useState("");
  const [reason, setReason] = useState("");
  const [pending, setPending] = useState<PendingSubmit | null>(null);
  const [warning, setWarning] = useState<string | null>(null);

  if (currentValue !== prevCurrentValue) {
    setPrevCurrentValue(currentValue);
    setBoolValue(currentValue === "true");
    if (kind === "int") setIntValue(Number(currentValue));
  }

  useEffect(() => {
    setChangedBy(localStorage.getItem(LS_KEY) ?? "");
  }, []);

  const canSubmit = changedBy.trim().length > 0 && reason.trim().length > 0;

  const sourceBadge =
    effectiveSource === "env"
      ? "from env"
      : updatedAt
        ? `set by ${updatedBy ?? "?"} · ${formatUtcTimestamp(updatedAt)}`
        : `set by ${updatedBy ?? "?"}`;

  function needsAcknowledge(nextValue: boolean | number): boolean {
    if (settingKey === "live_kill_engaged") {
      return nextValue === false && initialBool === true;
    }
    if (kind === "bool") return nextValue === true && initialBool === false;
    return Number(nextValue) > initialInt;
  }

  function ackPayload(nextValue: boolean | number): PendingSubmit["modal"] {
    if (settingKey === "live_kill_engaged") {
      return {
        variant: "red" as const,
        title: "Clear system live kill switch?",
        body: "This lifts the aggregate-drawdown circuit breaker so unhalted live strategies can submit orders again.",
        acknowledgement: "I understand this clears the live kill switch",
      };
    }
    if (kind === "bool") {
      return {
        variant: "red" as const,
        title: "Enable live trading?",
        body: "This enables live order submission. Strategies in mode='live' will start sending orders to the broker.",
        acknowledgement: "I understand this enables live trading",
      };
    }
    return {
      variant: "yellow" as const,
      title: "Raise the live cap?",
      body: `Raises the live-strategy cap from ${initialInt} to ${nextValue}. Promotion attempts above the cap are blocked; this lifts that block.`,
      acknowledgement: "I understand this raises live cap",
    };
  }

  function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!canSubmit) return;
    const nextValue: boolean | number =
      kind === "bool" ? boolValue : intValue;
    if (needsAcknowledge(nextValue)) {
      setPending({ value: nextValue, modal: ackPayload(nextValue) });
      return;
    }
    doSubmit(nextValue);
  }

  function doSubmit(value: boolean | number) {
    mutation.mutate(
      {
        key: settingKey,
        body: { value, changed_by: changedBy.trim(), reason: reason.trim() },
      },
      {
        onSuccess: (data) => {
          localStorage.setItem(LS_KEY, changedBy.trim());
          setWarning(data.warning ?? null);
          setPending(null);
        },
      },
    );
  }

  return (
    <Card
      title={label}
      right={<span className="text-text-muted">{sourceBadge}</span>}
    >
      {description && (
        <p className="text-sm text-text-muted mb-3">{description}</p>
      )}

      {warning && (
        <div className="mb-3 rounded-md border border-warning bg-warning/10 px-3 py-2 text-sm text-text">
          {warning}
        </div>
      )}

      <form onSubmit={onSubmit} className="space-y-3">
        {kind === "bool" ? (
          <label className="flex items-center gap-2 text-sm text-text cursor-pointer">
            <input
              type="checkbox"
              checked={boolValue}
              onChange={(e) => setBoolValue(e.target.checked)}
              aria-label={checkboxLabel ?? "Enable live trading"}
            />
            {checkboxLabel ?? "Enable"}
          </label>
        ) : (
          <div>
            <label
              htmlFor={`${settingKey}-int-value`}
              className="block text-sm text-text-muted mb-1"
            >
              New value
            </label>
            <input
              id={`${settingKey}-int-value`}
              type="number"
              value={intValue}
              onChange={(e) => setIntValue(Number(e.target.value))}
              min={1}
              className="w-full rounded-md border border-border-subtle bg-surface-raised px-3 py-2 text-text text-sm"
            />
          </div>
        )}

        <div>
          <label
            htmlFor={`${settingKey}-changed-by`}
            className="block text-sm text-text-muted mb-1"
          >
            Changed by
          </label>
          <input
            id={`${settingKey}-changed-by`}
            type="text"
            value={changedBy}
            onChange={(e) => setChangedBy(e.target.value)}
            placeholder="Your name or identifier"
            maxLength={128}
            className="w-full rounded-md border border-border-subtle bg-surface-raised px-3 py-2 text-text text-sm"
          />
        </div>

        <div>
          <label
            htmlFor={`${settingKey}-reason`}
            className="block text-sm text-text-muted mb-1"
          >
            Reason
          </label>
          <textarea
            id={`${settingKey}-reason`}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Why are you changing this setting?"
            rows={2}
            maxLength={1024}
            className="w-full rounded-md border border-border-subtle bg-surface-raised px-3 py-2 text-text text-sm resize-none"
          />
        </div>

        <div className="flex items-center gap-3">
          <Button
            type="submit"
            variant="primary"
            disabled={!canSubmit || mutation.isPending}
          >
            {mutation.isPending ? "Saving…" : "Submit"}
          </Button>
          {mutation.isError && (
            <span className="text-negative text-xs">
              {(mutation.error as Error)?.message ?? "Save failed"}
            </span>
          )}
        </div>
      </form>

      {pending && (
        <AcknowledgeModal
          open={true}
          variant={pending.modal.variant}
          title={pending.modal.title}
          body={pending.modal.body}
          acknowledgement={pending.modal.acknowledgement}
          onConfirm={() => doSubmit(pending.value)}
          onCancel={() => setPending(null)}
        />
      )}
    </Card>
  );
}
