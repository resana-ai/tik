import { defineConfig, devices } from "@playwright/test";

/**
 * E2E against the e2e profile (scripts/e2e-up.sh: the API with an in-process stand-in for Core, a mock sign-in,
 * the panel on :3900 and the portal on :3910) or the compose stack. CHROME_PATH pins a browser in a sandbox.
 */
const launchOptions = process.env.CHROME_PATH
  ? { executablePath: process.env.CHROME_PATH, args: ["--no-sandbox", "--no-proxy-server"] }
  : {};

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 2 : 0,
  timeout: 90_000,
  reporter: [["html", { open: "never" }], ["list"]],
  use: {
    baseURL: process.env.BASE_URL ?? "http://localhost:3900",
    locale: "fa-IR",
    timezoneId: "Asia/Tehran",
    trace: "retain-on-failure",
    launchOptions,
  },
  projects: [
    { name: "desktop-fa", testIgnore: /demo\.spec\.ts/, use: { ...devices["Desktop Chrome"] } },
    { name: "mobile-fa", testIgnore: /(demo|journey)\.spec\.ts/, use: { ...devices["Pixel 7"] } },
    {
      name: "desktop-en",
      testIgnore: /(demo|journey)\.spec\.ts/,
      use: { ...devices["Desktop Chrome"], locale: "en-US" },
    },
    {
      name: "demo",
      testMatch: /demo\.spec\.ts/,
      use: { ...devices["Desktop Chrome"], video: { mode: "on", size: { width: 1280, height: 800 } } },
    },
  ],
});
