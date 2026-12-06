import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";

import { AcknowledgeModal } from "../AcknowledgeModal";

describe("AcknowledgeModal", () => {
  it("disables confirm until acknowledge checkbox is checked", () => {
    const onConfirm = vi.fn();
    render(
      <AcknowledgeModal
        open
        title="Enable live trading?"
        body="This enables live order submission."
        acknowledgement="I understand this enables live trading"
        variant="red"
        onConfirm={onConfirm}
        onCancel={() => {}}
      />,
    );
    const confirm = screen.getByRole("button", { name: /confirm/i });
    expect(confirm).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox"));
    expect(confirm).toBeEnabled();
    fireEvent.click(confirm);
    expect(onConfirm).toHaveBeenCalledOnce();
  });

  it("calls onCancel when cancel is clicked", () => {
    const onCancel = vi.fn();
    render(
      <AcknowledgeModal
        open
        title="x"
        body="y"
        acknowledgement="z"
        variant="yellow"
        onConfirm={() => {}}
        onCancel={onCancel}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: /cancel/i }));
    expect(onCancel).toHaveBeenCalledOnce();
  });

  it("renders nothing when open=false", () => {
    const { container } = render(
      <AcknowledgeModal
        open={false}
        title="x"
        body="y"
        acknowledgement="z"
        variant="red"
        onConfirm={() => {}}
        onCancel={() => {}}
      />,
    );
    expect(container.firstChild).toBeNull();
  });

  it("does not dismiss on Escape key (safety-critical, dismissable=false)", () => {
    const onCancel = vi.fn();
    render(
      <AcknowledgeModal
        open
        title="x"
        body="y"
        acknowledgement="z"
        variant="red"
        onConfirm={() => {}}
        onCancel={onCancel}
      />,
    );
    fireEvent.keyDown(window, { key: "Escape" });
    expect(onCancel).not.toHaveBeenCalled();
  });
});
