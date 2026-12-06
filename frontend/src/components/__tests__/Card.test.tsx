import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Card } from "../Card";

describe("Card", () => {
  it("renders title and children", () => {
    render(
      <Card title="Equity">
        <p>$12,345</p>
      </Card>,
    );
    expect(screen.getByText("Equity")).toBeInTheDocument();
    expect(screen.getByText("$12,345")).toBeInTheDocument();
  });

  it("omits the header when no title and no right slot", () => {
    const { container } = render(<Card>body only</Card>);
    expect(container.querySelector("h2")).toBeNull();
    expect(screen.getByText("body only")).toBeInTheDocument();
  });

  it("merges custom className", () => {
    const { container } = render(<Card className="custom-cls">x</Card>);
    expect(container.firstChild).toHaveClass("custom-cls");
  });
});
