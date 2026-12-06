import { test, expect } from "@playwright/test";
import { execSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { writeFileSync, unlinkSync } from "node:fs";
import * as path from "node:path";
import * as os from "node:os";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const REPO_ROOT = path.resolve(__dirname, "..", "..");

function runPyScript(script: string): void {
  const tmp = path.join(os.tmpdir(), `e2e_quarantine_${Date.now()}.py`);
  writeFileSync(tmp, script, "utf8");
  try {
    execSync(`.venv/bin/python ${tmp}`, {
      cwd: REPO_ROOT,
      env: { ...process.env, POSTGRES_DB: "tradingtool_e2e" },
      stdio: "inherit",
    });
  } finally {
    unlinkSync(tmp);
  }
}

const CLEAN_SCRIPT = `\
import asyncio
from tradingtool.db import get_session
from sqlalchemy import text

async def clean() -> None:
    async with get_session() as s:
        await s.execute(text("DELETE FROM ticker_quarantines WHERE reason LIKE 'e2e%'"))
        await s.commit()

asyncio.run(clean())
`;

const SEED_SCRIPT = `\
import asyncio
from datetime import UTC, datetime, timedelta
from tradingtool.db import get_session
from tradingtool.services.quarantine_service import quarantine_ticker

async def seed() -> None:
    async with get_session() as s:
        await quarantine_ticker(
            s,
            strategy_name="dual_momentum_weekly",
            ticker="TLT",
            expires_at=datetime.now(UTC) + timedelta(hours=2),
            source="news",
            reason="e2e: seeded for quarantine spec",
        )
        await s.commit()

asyncio.run(seed())
`;

test.describe("ticker quarantine", () => {
  test.beforeEach(() => {
    runPyScript(CLEAN_SCRIPT);
  });

  test("seeded quarantine renders on dashboard alert + strategy quarantines tab", async ({
    page,
  }) => {
    runPyScript(SEED_SCRIPT);

    // Dashboard alert appears.
    await page.goto("/");
    await expect(
      page.getByText(/dual_momentum_weekly: 1 ticker quarantined/i),
    ).toBeVisible({ timeout: 10_000 });

    // Strategy detail quarantines tab shows the seeded row.
    await page.goto("/strategies/dual_momentum_weekly");
    await page.getByRole("tab", { name: /quarantines/i }).click();
    await expect(
      page.getByRole("heading", { name: /active quarantines/i }),
    ).toBeVisible({ timeout: 10_000 });
    await expect(page.getByText("TLT")).toBeVisible({ timeout: 5_000 });
  });
});
