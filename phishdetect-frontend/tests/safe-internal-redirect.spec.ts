import { expect, test, type Page } from "@playwright/test";
import { safeInternalRedirect } from "../src/safe-internal-redirect";

const validPaths = [
  "/dashboard",
  "/history",
  "/scan/url",
  "/dashboard?tab=recent",
  "/history#results",
];

const unsafePaths = [
  "//evil.example",
  "/\\evil.example",
  "\\evil.example",
  "https://evil.example",
  "http://evil.example",
  "javascript:alert(1)",
  "data:text/html,owned",
  "/%5Cevil.example",
  "/%2F%2Fevil.example",
  "/%0aevil.example",
  "/dashboard%0d%0aLocation:%20https://evil.example",
  "/%",
  " /dashboard",
  "/dashboard ",
];

test("safeInternalRedirect preserves valid internal paths and query/hash", () => {
  for (const path of validPaths) {
    expect(safeInternalRedirect(path, "/")).toBe(path);
  }
});

test("safeInternalRedirect rejects external, backslash, control and encoded variants", () => {
  for (const path of unsafePaths) {
    expect(safeInternalRedirect(path, "/dashboard")).toBe("/dashboard");
  }
});

async function mockLogin(page: Page) {
  await page.route("**/health", route => route.fulfill({ json: { status: "ok" } }));
  await page.route("**/api/auth/google/status", route => route.fulfill({ json: { enabled: false } }));
  await page.route("**/api/auth/login", route => route.fulfill({
    json: { access_token: "test-access-token", refresh_token: "test-refresh-token", token_type: "bearer", expires_in_hours: 1 },
  }));
  await page.route("**/api/auth/me", route => route.fulfill({
    json: { id: "security-test-user", username: "Security test", email: "security@example.com", role: "user", status: "active", created_at: "2026-11-07T00:00:00Z" },
  }));
  await page.route("**/api/history?**", route => route.fulfill({ json: { items: [], total: 0, page: 1, page_size: 20 } }));
  await page.route("**/api/url-engine", route => route.fulfill({ json: { provider: "c3_url", default_model: "c3-url", status: "ready", message: "ready" } }));
  await page.route("**/api/email-engine", route => route.fulfill({ json: { provider: "c3", default_model: "c3-ft", status: "ready", message: "ready" } }));
}

async function openLoginWithDestination(page: Page, destination: string) {
  await page.addInitScript((from) => {
    window.history.replaceState({ idx: 0, key: "security-test", usr: { from } }, "", "/login");
  }, destination);
  await page.goto("/login");
}

test("successful login keeps a valid internal destination", async ({ page }) => {
  await mockLogin(page);
  await openLoginWithDestination(page, "/history#results");
  await page.locator("#login-email").fill("security@example.com");
  await page.locator("#login-password").fill("FixturePassword123!");
  await page.locator('button[type="submit"]').click();
  await expect(page).toHaveURL(/\/history#results$/);
});

test("successful login rejects a crafted destination instead of leaving the app", async ({ page }) => {
  await mockLogin(page);
  await openLoginWithDestination(page, "/%2F%2Fevil.example");
  await page.locator("#login-email").fill("security@example.com");
  await page.locator("#login-password").fill("FixturePassword123!");
  await page.locator('button[type="submit"]').click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page).not.toHaveURL(/evil\.example/);
});
