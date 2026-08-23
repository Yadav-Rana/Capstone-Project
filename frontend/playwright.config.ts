import { defineConfig, devices } from "@playwright/test";

// Browser E2E against the running dev servers (backend :8000 with the stub
// engine, next dev :3000). The specs live in tests/ (local only, gitignored -
// same policy as backend/tests/); tests/run.py drives them and cleans the
// dev DB afterwards.
export default defineConfig({
  testDir: "./tests",
  timeout: 420_000, // slow Neon days: every step is a real network round-trip
  expect: { timeout: 60_000 }, // each assertion may sit behind a Neon round-trip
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
