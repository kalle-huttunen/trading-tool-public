import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { Sidebar } from "../Sidebar";

const EXPECTED_LABELS = [
  "Dashboard",
  "Strategies",
  "Promotion",
  "Backtests",
  "Universe",
  "Markets",
  "Settings",
];

describe("Sidebar", () => {
  it("renders one link per expected route", () => {
    render(
      <MemoryRouter initialEntries={["/"]}>
        <Sidebar />
      </MemoryRouter>,
    );
    for (const label of EXPECTED_LABELS) {
      expect(
        screen.getByRole("link", { name: new RegExp(label, "i") }),
      ).toBeInTheDocument();
    }
  });

  it("marks the active route", () => {
    render(
      <MemoryRouter initialEntries={["/promotion"]}>
        <Sidebar />
      </MemoryRouter>,
    );
    const promotionLink = screen.getByRole("link", { name: /promotion/i });
    expect(promotionLink.className).toContain("text-accent");
  });
});
