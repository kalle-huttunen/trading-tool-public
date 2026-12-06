import { test, expect } from "@playwright/test";

test("dashboard shows the seeded strategy + cash totals", async ({ page }) => {
  await page.goto("/");

  // MetricsTiles renders five tiles after the cash dashboard surfacing landed.
  await expect(page.getByText("Total equity")).toBeVisible();
  await expect(page.getByText("Total cash")).toBeVisible();
  await expect(page.getByText("Today's P&L (live)")).toBeVisible();
  await expect(page.getByText("30-day P&L")).toBeVisible();
  await expect(page.getByText("Max drawdown (30d)")).toBeVisible();

  // The seeded strategy + its cash row appear in the strategy grid.
  await expect(page.getByText("dual_momentum_weekly")).toBeVisible();
  // The card has a Cash dt/dd row.
  const cashLabels = page.getByText("Cash", { exact: true });
  await expect(cashLabels.first()).toBeVisible();
});

test("clicking the strategy card navigates to detail", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "dual_momentum_weekly" }).click();
  await expect(page).toHaveURL("/strategies/dual_momentum_weekly");
  await expect(
    page.getByRole("heading", { name: /dual_momentum_weekly/i })
  ).toBeVisible({ timeout: 5_000 });
});
