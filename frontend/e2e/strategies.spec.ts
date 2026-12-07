import { test, expect } from "@playwright/test";

test("halt + unhalt round-trip on dual_momentum_weekly", async ({ page }) => {
  await page.goto("/strategies");
  await expect(page.getByText("dual_momentum_weekly")).toBeVisible();

  // Defensive: if a prior failing run left the strategy halted, unhalt first.
  const unhaltMaybe = page.locator(
    `[data-testid="unhalt-button-dual_momentum_weekly"]`
  );
  if (await unhaltMaybe.count()) {
    await unhaltMaybe.click();
    const confirmCleanup = page.getByRole("button", { name: /confirm unhalt/i });
    if (await confirmCleanup.isVisible().catch(() => false)) {
      await confirmCleanup.click();
    }
    await expect(unhaltMaybe).not.toBeVisible({ timeout: 5_000 });
  }

  // Halt. The inline button fires immediately — no confirm modal.
  await page
    .locator(`[data-testid="halt-button-dual_momentum_weekly"]`)
    .click();

  // Status badge flips to halted.
  await expect(page.getByText("halted", { exact: true })).toBeVisible({
    timeout: 10_000,
  });

  // Unhalt button is now visible (halt button is gone). Live strategies prompt for confirmation.
  await page
    .locator(`[data-testid="unhalt-button-dual_momentum_weekly"]`)
    .click();
  const confirmUnhalt = page.getByRole("button", { name: /confirm unhalt/i });
  if (await confirmUnhalt.isVisible().catch(() => false)) {
    await confirmUnhalt.click();
  }

  // halted badge disappears; enabled badge is back.
  await expect(page.getByText("halted", { exact: true })).not.toBeVisible({
    timeout: 10_000,
  });
  await expect(
    page.locator(`[data-testid="halt-button-dual_momentum_weekly"]`)
  ).toBeVisible({ timeout: 10_000 });
});
