import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, it, expect, vi, beforeEach } from "vitest";

import { WritableSettingForm } from "../WritableSettingForm";
import * as systemApi from "../../../api/system";

const queryClient = () =>
  new QueryClient({ defaultOptions: { queries: { retry: false } } });

function wrap(ui: React.ReactElement) {
  return <QueryClientProvider client={queryClient()}>{ui}</QueryClientProvider>;
}

beforeEach(() => {
  localStorage.clear();
  vi.restoreAllMocks();
});

describe("WritableSettingForm — live_trading_enabled", () => {
  it("disables submit until reason + changed_by are non-empty", () => {
    render(
      wrap(
        <WritableSettingForm
          settingKey="live_trading_enabled"
          kind="bool"
          label="Live trading enabled"
          description="Master kill switch for live order submission."
          currentValue="false"
          effectiveSource="env"
          updatedBy={null}
          updatedAt={null}
        />,
      ),
    );
    const submit = screen.getByRole("button", { name: /submit/i });
    expect(submit).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/changed by/i), {
      target: { value: "kalle" },
    });
    expect(submit).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/reason/i), {
      target: { value: "test" },
    });
    expect(submit).toBeEnabled();
  });

  it("opens red acknowledge modal on false→true and blocks until acknowledged", async () => {
    const update = vi
      .spyOn(systemApi, "updateSetting")
      .mockResolvedValue({
        setting: {
          key: "live_trading_enabled", value: "true", sensitive: false,
          writable: true, effective_source: "system_settings",
          updated_by: "kalle", updated_at: "2026-05-16T12:00:00Z",
        },
        history_entry: {
          id: 1, key: "live_trading_enabled",
          old_value: null, new_value: { enabled: true },
          changed_at: "2026-05-16T12:00:00Z",
          changed_by: "kalle", reason: "enable",
        },
        warning: null,
      });

    render(
      wrap(
        <WritableSettingForm
          settingKey="live_trading_enabled"
          kind="bool"
          label="Live trading"
          description=""
          currentValue="false"
          effectiveSource="env"
          updatedBy={null}
          updatedAt={null}
        />,
      ),
    );
    fireEvent.click(screen.getByRole("checkbox", { name: /enable/i }));
    fireEvent.change(screen.getByLabelText(/changed by/i), {
      target: { value: "kalle" },
    });
    fireEvent.change(screen.getByLabelText(/reason/i), {
      target: { value: "enable" },
    });
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));

    // Modal opens; confirm disabled until acknowledge.
    const confirm = await screen.findByRole("button", { name: /confirm/i });
    expect(confirm).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox", { name: /understand/i }));
    expect(confirm).toBeEnabled();
    fireEvent.click(confirm);

    await waitFor(() =>
      expect(update).toHaveBeenCalledWith("live_trading_enabled", {
        value: true, changed_by: "kalle", reason: "enable",
      }),
    );
  });

  it("submits directly without modal on true→false", async () => {
    const update = vi
      .spyOn(systemApi, "updateSetting")
      .mockResolvedValue({
        setting: { key: "live_trading_enabled", value: "false", sensitive: false, writable: true, effective_source: "system_settings", updated_by: "op", updated_at: "2026-05-16T12:00:00Z" },
        history_entry: { id: 1, key: "live_trading_enabled", old_value: { enabled: true }, new_value: { enabled: false }, changed_at: "2026-05-16T12:00:00Z", changed_by: "op", reason: "off" },
        warning: null,
      });
    render(
      wrap(
        <WritableSettingForm
          settingKey="live_trading_enabled"
          kind="bool"
          label="Live trading"
          description=""
          currentValue="true"
          effectiveSource="system_settings"
          updatedBy="op"
          updatedAt="2026-05-16T11:00:00Z"
        />,
      ),
    );
    // Default toggle reflects current (true). Click to false.
    fireEvent.click(screen.getByRole("checkbox", { name: /enable/i }));
    fireEvent.change(screen.getByLabelText(/changed by/i), { target: { value: "op" } });
    fireEvent.change(screen.getByLabelText(/reason/i), { target: { value: "off" } });
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));
    await waitFor(() =>
      expect(update).toHaveBeenCalledWith("live_trading_enabled", {
        value: false, changed_by: "op", reason: "off",
      }),
    );
  });
});

describe("WritableSettingForm — system_max_live_strategies", () => {
  it("opens yellow modal on cap-up; submits directly on cap-down", async () => {
    const update = vi.spyOn(systemApi, "updateSetting").mockResolvedValue({
      setting: { key: "system_max_live_strategies", value: "5", sensitive: false, writable: true, effective_source: "system_settings", updated_by: "k", updated_at: "2026-05-16T12:00:00Z" },
      history_entry: { id: 1, key: "system_max_live_strategies", old_value: { max: 3 }, new_value: { max: 5 }, changed_at: "2026-05-16T12:00:00Z", changed_by: "k", reason: "bump" },
      warning: null,
    });

    render(
      wrap(
        <WritableSettingForm
          settingKey="system_max_live_strategies"
          kind="int"
          label="Max live strategies"
          description=""
          currentValue="3"
          effectiveSource="env"
          updatedBy={null}
          updatedAt={null}
        />,
      ),
    );

    const input = screen.getByLabelText(/new value/i);
    fireEvent.change(input, { target: { value: "5" } });
    fireEvent.change(screen.getByLabelText(/changed by/i), { target: { value: "k" } });
    fireEvent.change(screen.getByLabelText(/reason/i), { target: { value: "bump" } });
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));

    const confirm = await screen.findByRole("button", { name: /confirm/i });
    fireEvent.click(screen.getByRole("checkbox", { name: /raises live cap/i }));
    fireEvent.click(confirm);
    await waitFor(() =>
      expect(update).toHaveBeenCalledWith("system_max_live_strategies", {
        value: 5, changed_by: "k", reason: "bump",
      }),
    );

    // Now test cap-down — no modal.
    update.mockClear();
    fireEvent.change(input, { target: { value: "2" } });
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));
    await waitFor(() =>
      expect(update).toHaveBeenCalledWith("system_max_live_strategies", {
        value: 2, changed_by: "k", reason: "bump",
      }),
    );
  });

  it("shows warning banner when response includes one", async () => {
    vi.spyOn(systemApi, "updateSetting").mockResolvedValue({
      setting: { key: "system_max_live_strategies", value: "1", sensitive: false, writable: true, effective_source: "system_settings", updated_by: "k", updated_at: "2026-05-16T12:00:00Z" },
      history_entry: { id: 1, key: "system_max_live_strategies", old_value: { max: 3 }, new_value: { max: 1 }, changed_at: "2026-05-16T12:00:00Z", changed_by: "k", reason: "tighten" },
      warning: "Lowered cap to 1; you currently have 3 live strategies. No new live promotions allowed until at least 2 demotions.",
    });
    render(
      wrap(
        <WritableSettingForm
          settingKey="system_max_live_strategies"
          kind="int"
          label="Max live strategies"
          description=""
          currentValue="3"
          effectiveSource="env"
          updatedBy={null}
          updatedAt={null}
        />,
      ),
    );
    fireEvent.change(screen.getByLabelText(/new value/i), { target: { value: "1" } });
    fireEvent.change(screen.getByLabelText(/changed by/i), { target: { value: "k" } });
    fireEvent.change(screen.getByLabelText(/reason/i), { target: { value: "tighten" } });
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));
    expect(await screen.findByText(/Lowered cap to 1/)).toBeInTheDocument();
  });
});

describe("WritableSettingForm — localStorage", () => {
  it("pre-fills changed_by from localStorage", () => {
    localStorage.setItem("settings.changed_by", "remembered");
    render(
      wrap(
        <WritableSettingForm
          settingKey="live_trading_enabled" kind="bool" label="x" description=""
          currentValue="false" effectiveSource="env"
          updatedBy={null} updatedAt={null}
        />,
      ),
    );
    expect(screen.getByLabelText(/changed by/i)).toHaveValue("remembered");
  });

  it("persists changed_by on successful submit", async () => {
    vi.spyOn(systemApi, "updateSetting").mockResolvedValue({
      setting: { key: "live_trading_enabled", value: "false", sensitive: false, writable: true, effective_source: "system_settings", updated_by: "new-name", updated_at: "2026-05-16T12:00:00Z" },
      history_entry: { id: 1, key: "live_trading_enabled", old_value: { enabled: true }, new_value: { enabled: false }, changed_at: "2026-05-16T12:00:00Z", changed_by: "new-name", reason: "off" },
      warning: null,
    });
    render(
      wrap(
        <WritableSettingForm
          settingKey="live_trading_enabled" kind="bool" label="x" description=""
          currentValue="true" effectiveSource="system_settings"
          updatedBy="o" updatedAt="2026-05-16T11:00:00Z"
        />,
      ),
    );
    fireEvent.click(screen.getByRole("checkbox", { name: /enable/i }));
    fireEvent.change(screen.getByLabelText(/changed by/i), { target: { value: "new-name" } });
    fireEvent.change(screen.getByLabelText(/reason/i), { target: { value: "off" } });
    fireEvent.click(screen.getByRole("button", { name: /submit/i }));
    await waitFor(() =>
      expect(localStorage.getItem("settings.changed_by")).toBe("new-name"),
    );
  });
});
