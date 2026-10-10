import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  timeout: 60000,
  workers: 1,
  use: { baseURL: process.env.UI_BASE_URL || "http://localhost:5173", channel: "msedge", headless: true, trace: "retain-on-failure" },
});
