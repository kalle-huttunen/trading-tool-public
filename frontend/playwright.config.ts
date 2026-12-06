import { defineConfig, devices } from "@playwright/test";

const REPO_ROOT = "..";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 30_000,
  globalSetup: "./e2e/global-setup.ts",
  reporter: [["html", { outputFolder: "playwright-report", open: "never" }]],
  use: {
    baseURL: "http://localhost:5194",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command:
        "cd " + REPO_ROOT +
        " && POSTGRES_DB=tradingtool_e2e" +
        " ALPACA_API_KEY=test-key" +
        " ALPACA_API_SECRET=test-secret" +
        " ALPACA_BASE_URL_PAPER=https://paper-api.alpaca.markets" +
        " ALPACA_DATA_BASE_URL=https://data.alpaca.markets" +
        " ENABLE_SCHEDULER_LIFESPAN=false" +
        " SKIP_BROKER_PROBE=true" +
        " LOG_LEVEL=WARNING" +
        " FRONTEND_ORIGIN=http://localhost:5194" +
        " .venv/bin/uvicorn tradingtool.main:app" +
        " --host 127.0.0.1 --port 8301",
      url: "http://127.0.0.1:8301/health",
      timeout: 30_000,
      reuseExistingServer: false,
    },
    {
      command:
        "VITE_API_BASE_URL=http://127.0.0.1:8301 npm run dev -- --port 5194 --strictPort",
      url: "http://localhost:5194/",
      timeout: 30_000,
      reuseExistingServer: false,
    },
  ],
});
