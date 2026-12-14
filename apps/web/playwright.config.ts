import { defineConfig, devices } from "@playwright/test";

/**
 * Browser tests against the full LOCAL stack: Supabase (`pnpm supabase:start`), the API
 * (`pnpm api:dev`) and the web app (started here if not already running).
 *
 * Locally they drive the installed Microsoft Edge: Windows Smart App Control blocks Playwright's own
 * unsigned browser download (DECISION_LOG D-22). CI sets E2E_BROWSER=chromium.
 */
const useBundledChromium = process.env.E2E_BROWSER === "chromium";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["github"], ["html", { open: "never" }]] : "list",
  timeout: 60_000,
  // Sign-up and organisation creation go through Supabase and the API; under parallel load on the dev
  // server they can take longer than Playwright's default 5 s per check.
  expect: { timeout: 15_000 },
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    trace: "retain-on-failure",
  },
  projects: [
    {
      name: useBundledChromium ? "chromium" : "edge",
      use: useBundledChromium ? { ...devices["Desktop Chrome"] } : { ...devices["Desktop Edge"], channel: "msedge" },
    },
  ],
  webServer: {
    command: process.env.CI ? "pnpm start" : "pnpm dev",
    url: "http://localhost:3000",
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
  },
});
