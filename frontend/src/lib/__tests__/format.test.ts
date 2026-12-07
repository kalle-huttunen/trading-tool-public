import { describe, expect, it } from "vitest";
import {
  formatCriterionValue,
  formatMoney,
  formatPct,
  formatPrice,
  formatQty,
  formatSignedMoney,
  formatUtcTimestamp,
} from "../format";

describe("formatMoney", () => {
  it("formats a string decimal as currency", () => {
    expect(formatMoney("1234.56")).toBe("€1,235");
  });
  it("formats USD when requested", () => {
    expect(formatMoney("11195", "USD")).toBe("$11,195");
  });
  it("handles null", () => {
    expect(formatMoney(null)).toContain("—");
  });
});

describe("formatPrice and formatQty", () => {
  it("preserves cents on share prices", () => {
    expect(formatPrice("737.42", "USD")).toBe("$737.42");
  });
  it("strips trailing decimal zeroes from whole quantities", () => {
    expect(formatQty("13.000000")).toBe("13");
    expect(formatQty("13.250000")).toBe("13.25");
  });
});

describe("formatSignedMoney", () => {
  it("prefixes positive values with +", () => {
    expect(formatSignedMoney("100")).toBe("+€100");
  });
  it("does not prefix zero or sub-unit values that round to zero", () => {
    expect(formatSignedMoney("0")).toBe("€0");
    expect(formatSignedMoney("0.3", "USD")).toBe("$0");
    expect(formatSignedMoney("-0.3", "USD")).toBe("$0");
  });
  it("renders negative values with a minus sign", () => {
    expect(formatSignedMoney("-50")).toMatch(/-/);
  });
});

describe("formatCriterionValue and formatUtcTimestamp", () => {
  it("formats days, ratios, and percentages by criterion semantics", () => {
    expect(formatCriterionValue("min_paper_days", 30)).toBe("30 days");
    expect(formatCriterionValue("min_sharpe", 1.1)).toBe("1.10");
    expect(formatCriterionValue("max_drawdown", -0.036)).toBe("3.6%");
  });
  it("appends UTC to formatted timestamps", () => {
    expect(formatUtcTimestamp("2026-12-06T22:40:12Z")).toBe(
      "2026-12-06 22:40 UTC",
    );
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
