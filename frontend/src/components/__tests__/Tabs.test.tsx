import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Tabs } from "../Tabs";

describe("Tabs", () => {
  it("renders the active tab's content", () => {
    render(
      <Tabs
        activeId="b"
        onChange={vi.fn()}
        tabs={[
          { id: "a", label: "A", content: <p>A body</p> },
          { id: "b", label: "B", content: <p>B body</p> },
        ]}
      />,
    );
    expect(screen.getByText("B body")).toBeInTheDocument();
    expect(screen.queryByText("A body")).toBeNull();
  });

  it("calls onChange when a tab is clicked", async () => {
    const onChange = vi.fn();
    render(
      <Tabs
        activeId="a"
        onChange={onChange}
        tabs={[
          { id: "a", label: "A", content: <p>A body</p> },
          { id: "b", label: "B", content: <p>B body</p> },
        ]}
      />,
    );
    await userEvent.click(screen.getByRole("tab", { name: "B" }));
    expect(onChange).toHaveBeenCalledWith("b");
  });
});
