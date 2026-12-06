import { execSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import * as path from "node:path";

async function globalSetup() {
  const __filename = fileURLToPath(import.meta.url);
  const __dirname = path.dirname(__filename);
  const repoRoot = path.resolve(__dirname, "..", "..");
  execSync(".venv/bin/python scripts/e2e_seed.py", {
    cwd: repoRoot,
    env: { ...process.env, POSTGRES_DB: "tradingtool_e2e" },
    stdio: "inherit",
  });
}

export default globalSetup;
