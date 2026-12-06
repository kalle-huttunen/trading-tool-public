import { describe, expect, it } from "vitest";
import { formatMoney, formatPct, formatSignedMoney } from "../format";

describe("formatMoney", () => {
  it("formats a string decimal as currency", () => {
    expect(formatMoney("1234.56")).toBe("€1,235");
  });
  it("handles null", () => {
    expect(formatMoney(null)).toContain("—");
  });
});

describe("formatSignedMoney", () => {
  it("prefixes positive values with +", () => {
    expect(formatSignedMoney("100")).toBe("+€100");
  });
  it("does not prefix zero", () => {
    expect(formatSignedMoney("0")).toBe("€0");
  });
  it("renders negative values with a minus sign", () => {
    expect(formatSignedMoney("-50")).toMatch(/-/);
  });
});

describe("formatPct", () => {
  it("renders one decimal place by default", () => {
    expect(formatPct(-0.0512)).toBe("-5.1%");
  });
  it("handles null", () => {
    expect(formatPct(null)).toBe("—");
  });
});
