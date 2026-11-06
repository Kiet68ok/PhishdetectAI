import { defineConfig } from "@playwright/test";

const externalBaseUrl = process.env.UI_BASE_URL;
const testPort = process.env.PLAYWRIGHT_PORT || "5174";
const baseURL = externalBaseUrl || `http://127.0.0.1:${testPort}`;

export default defineConfig({
  testDir: "./tests",
  timeout: 60000,
  workers: 1,
  use: { baseURL, channel: "msedge", headless: true, trace: "retain-on-failure", screenshot: "only-on-failure" },
  // Local mock tests must be self-contained. In CI or when UI_BASE_URL is
  // supplied, Playwright uses the explicitly managed application instead.
  webServer: externalBaseUrl ? undefined : {
    command: `npm run dev -- --host 127.0.0.1 --port ${testPort} --strictPort`,
    url: baseURL,
    // Mock tests must exercise this worktree, not an unrelated dev server.
    // Set PW_REUSE_SERVER=1 only when deliberately testing a chosen server.
    reuseExistingServer: process.env.PW_REUSE_SERVER === "1",
    timeout: 120_000,
  },
});
