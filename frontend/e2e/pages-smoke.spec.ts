import { test, expect } from "@playwright/test";

interface PageEntry {
  path: string;
  heading: string | RegExp;
}

const PAGES: PageEntry[] = [
  { path: "/", heading: "Dashboard" },
  { path: "/strategies", heading: "Strategies" },
  { path: "/promotion", heading: "Promotion Center" },
  { path: "/backtests", heading: "Backtests" },
  { path: "/universe", heading: "Universe" },
  { path: "/markets", heading: "Markets" },
  { path: "/settings", heading: "Settings" },
];

for (const { path, heading } of PAGES) {
  test(`${path} loads cleanly with no console errors`, async ({ page }) => {
    const errors: string[] = [];
    page.on("pageerror", (err) => errors.push(`pageerror: ${String(err)}`));
    page.on("console", (msg) => {
      if (msg.type() === "error") {
        errors.push(`console.error: ${msg.text()}`);
      }
    });

    await page.goto(path);
    await expect(
      page.getByRole("heading", { name: heading, level: 1 })
    ).toBeVisible({ timeout: 10_000 });

    if (errors.length > 0) {
      throw new Error(
        `${path}: ${errors.length} console error(s):\n  ${errors.join("\n  ")}`
      );
    }
  });
}
