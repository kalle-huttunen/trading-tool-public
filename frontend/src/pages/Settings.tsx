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
  const cap = find("system_max_live_strategies");

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold text-text">Settings</h1>

      {live && (
        <WritableSettingForm
          settingKey="live_trading_enabled"
          kind="bool"
          label="Live trading enabled"
          description="Master kill switch for live order submission. When false, the pre-trade gate refuses every mode='live' order."
          currentValue={live.value}
          effectiveSource={live.effective_source}
          updatedBy={live.updated_by}
          updatedAt={live.updated_at}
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
      <SettingsHistoryCard
        settingKey="system_max_live_strategies"
        label="Max live strategies"
      />

      <SettingsReadOnlyTable values={values} />
    </div>
  );
}
