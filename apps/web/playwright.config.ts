import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  // tests/integration needs a real engine; it has its own config (npm run test:integration).
  testIgnore: ["integration/**"],
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  reporter: "line",
  use: {
    baseURL: "http://localhost:3000",
    trace: "on-first-retry",
  },
  webServer: {
    command: "npm run build && npm run start",
    url: "http://localhost:3000",
    // These tests exercise the packages/contracts fixture fallback deliberately, regardless
    // of whether a real `services/engine` happens to be running on the usual port locally.
    env: { ENGINE_BASE_URL: "http://127.0.0.1:9" },
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
