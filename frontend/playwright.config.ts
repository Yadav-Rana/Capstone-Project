import { defineConfig, devices } from "@playwright/test";

// Browser E2E against the running dev servers (backend :8000 with the stub
// engine, next dev :3000). The specs live in tests/ (local only, gitignored -
// same policy as backend/tests/); tests/run.py drives them and cleans the
// dev DB afterwards.
export default defineConfig({
  testDir: "./tests",
  timeout: 180_000,
  expect: { timeout: 15_000 },
  retries: 0,
  workers: 1,
  reporter: "list",
  outputDir: "./test-results",
  use: {
    baseURL: "http://localhost:3000",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "mobile", use: { ...devices["Pixel 7"] } },
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 800 } } },
  ],
});
