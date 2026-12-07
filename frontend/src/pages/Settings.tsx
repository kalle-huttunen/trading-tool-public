import { ShieldAlert } from "lucide-react";
import { useSettings } from "../api/hooks/useSystem";
import { Card } from "../components/Card";
import { SettingsHistoryCard } from "../components/settings/SettingsHistoryCard";
import { SettingsReadOnlyTable } from "../components/settings/SettingsReadOnlyTable";
import { WritableSettingForm } from "../components/settings/WritableSettingForm";

export default function Settings() {
  const query = useSettings();

  if (query.isLoading) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold text-text">Settings</h1>
        <p className="text-text-muted text-sm">Loading…</p>
      </div>
    );
  }

  if (query.isError || !query.data) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold text-text">Settings</h1>
        <Card title="Failed to load">
          <p className="text-text-muted text-sm">
            {(query.error as Error)?.message ?? "Unknown error"}
          </p>
        </Card>
      </div>
    );
  }

  const values = query.data.values;
  const find = (k: string) => values.find((v) => v.key === k);
  const live = find("live_trading_enabled");
  const kill = find("live_kill_engaged");
  const cap = find("system_max_live_strategies");

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold text-text">Settings</h1>

      {kill?.value === "true" ? (
        <div className="rounded-md border border-negative/40 bg-negative/10 px-4 py-3 text-sm text-text flex items-start gap-2.5">
          <ShieldAlert size={18} className="text-negative mt-0.5 shrink-0" />
          <div>
            <p className="font-semibold text-negative">
              System live kill switch is engaged
            </p>
            <p className="text-xs text-text-muted mt-0.5">
              Every live order is blocked at the pre-trade gate. Review strategy
              drawdowns, uncheck the kill switch below with an audited reason,
              and unhalt strategies individually when ready.
            </p>
          </div>
        </div>
      ) : null}

      {live && (
        <WritableSettingForm
          settingKey="live_trading_enabled"
          kind="bool"
          label="Live trading enabled"
          description="Master gate for live order submission. When false, the pre-trade gate refuses every mode='live' order."
          currentValue={live.value}
          effectiveSource={live.effective_source}
          updatedBy={live.updated_by}
          updatedAt={live.updated_at}
        />
      )}

      {kill && (
        <WritableSettingForm
          settingKey="live_kill_engaged"
          kind="bool"
          label="System live kill switch"
          checkboxLabel="Engage live kill switch (blocks all live orders)"
          description="Automatically engages on aggregate live drawdown breach. Uncheck and submit an audited reason to clear the circuit breaker."
          currentValue={kill.value}
          effectiveSource={kill.effective_source}
          updatedBy={kill.updated_by}
          updatedAt={kill.updated_at}
        />
      )}

      {cap && (
        <WritableSettingForm
          settingKey="system_max_live_strategies"
          kind="int"
          label="Max live strategies"
          description="Hard cap on simultaneous live strategies. Promotion attempts above this cap are rejected by the pre-trade gate."
          currentValue={cap.value}
          effectiveSource={cap.effective_source}
          updatedBy={cap.updated_by}
          updatedAt={cap.updated_at}
        />
      )}

      <SettingsHistoryCard
        settingKey="live_trading_enabled"
        label="Live trading enabled"
      />
      {kill ? (
        <SettingsHistoryCard
          settingKey="live_kill_engaged"
          label="System live kill switch"
        />
      ) : null}
      <SettingsHistoryCard
        settingKey="system_max_live_strategies"
        label="Max live strategies"
      />

      <SettingsReadOnlyTable values={values} />
    </div>
  );
}
