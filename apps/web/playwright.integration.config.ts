import { defineConfig, devices } from "@playwright/test";

/**
 * The web app against a real, running services/engine (no fixture fallback): the demo
 * journey across both surfaces. The tests share the engine's single demo account, so they
 * run one at a time. Needs the engine in DEMO_MODE with DEMO_RESET_KEY set, and the same
 * DEMO_API_TOKEN and DEMO_RESET_KEY in this environment.
 */
const PORT = 3100;

export default defineConfig({
  testDir: "./tests/integration",
  fullyParallel: false,
  workers: 1,
  forbidOnly: !!process.env.CI,
  reporter: "line",
  use: {
    baseURL: `http://localhost:${PORT}`,
    trace: "retain-on-failure",
  },
  webServer: {
    command: `npm run build && npm run start -- -p ${PORT}`,
    url: `http://localhost:${PORT}`,
    env: {
      ENGINE_BASE_URL: process.env.ENGINE_BASE_URL ?? "http://127.0.0.1:8000",
      DEMO_API_TOKEN: process.env.DEMO_API_TOKEN ?? "",
      DEMO_RESET_KEY: process.env.DEMO_RESET_KEY ?? "",
    },
    reuseExistingServer: false,
    timeout: 180_000,
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
