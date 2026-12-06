import { test, expect } from "@playwright/test";

const TEST_TICKER = "VTI"; // not in the seeded 8-ticker universe

test("add then remove a universe ticker", async ({ page }) => {
  await page.goto("/universe");

  // Defensive: if a prior failing run left VTI behind, clean it first.
  const staleRow = page.locator(`[data-testid="universe-row-${TEST_TICKER}"]`);
  if (await staleRow.count()) {
    await staleRow.getByRole("button", { name: /^Remove$/ }).click();
    // The confirm form is in a sibling <tr>, accessible from the page level.
    await page.getByLabel("who").fill("e2e-cleanup");
    await page.getByLabel("reason").fill("cleanup from prior run");
    await page.getByRole("button", { name: /confirm remove/i }).click();
    await expect(staleRow).not.toBeVisible({ timeout: 5_000 });
  }

  // Seeded universe shows the 8 standard tickers.
  await expect(page.getByText("SPY")).toBeVisible();

  // Open the Add Ticker modal.
  await page.getByRole("button", { name: "Add ticker" }).click();

  // The modal dialog appears.
  await expect(page.getByRole("dialog")).toBeVisible();

  // Fill all three required fields.
  await page.getByLabel("ticker").fill(TEST_TICKER);
  await page.getByLabel("who").fill("e2e-test");
  await page.getByLabel("reason").fill("e2e test add");

  // Submit via the "Add" button (type="submit").
  await page.getByRole("button", { name: /^Add$/ }).click();

  // Modal closes; the new row appears (React Query cache invalidation).
  await expect(
    page.locator(`[data-testid="universe-row-${TEST_TICKER}"]`)
  ).toBeVisible({ timeout: 10_000 });

  // Remove it. The Remove button is inside the row <tr>.
  const row = page.locator(`[data-testid="universe-row-${TEST_TICKER}"]`);
  await row.getByRole("button", { name: /^Remove$/ }).click();

  // Confirm form appears in the sibling <tr>; fill required fields + confirm.
  await page.getByLabel("who").fill("e2e-test");
  await page.getByLabel("reason").fill("e2e test remove");
  await page.getByRole("button", { name: /confirm remove/i }).click();

  // Row disappears.
  await expect(
    page.locator(`[data-testid="universe-row-${TEST_TICKER}"]`)
  ).not.toBeVisible({ timeout: 10_000 });
});
