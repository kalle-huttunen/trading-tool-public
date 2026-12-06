import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Modal } from "../Modal";

describe("Modal", () => {
  it("renders nothing when closed", () => {
    render(
      <Modal open={false} onClose={vi.fn()} title="X">
        body
      </Modal>,
    );
    expect(screen.queryByText("body")).toBeNull();
  });

  it("renders dialog when open", () => {
    render(
      <Modal open={true} onClose={vi.fn()} title="X">
        body
      </Modal>,
    );
    expect(screen.getByRole("dialog", { name: "X" })).toBeInTheDocument();
    expect(screen.getByText("body")).toBeInTheDocument();
  });

  it("calls onClose on Escape", async () => {
    const onClose = vi.fn();
    render(
      <Modal open={true} onClose={onClose} title="X">
        body
      </Modal>,
    );
    await userEvent.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalled();
  });
});
