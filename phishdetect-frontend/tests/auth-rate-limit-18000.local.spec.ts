import { expect, test } from "@playwright/test";
import { authError, retryAfterSeconds } from "../src/api/auth-errors";

const origin = "http://127.0.0.1:18000";
test.use({ baseURL: origin, trace: "off", screenshot: "off", video: "off" });

test.beforeEach(async ({ context }) => {
  await context.route("**/*", route => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
  await context.route("**/api/auth/google/status", route => route.fulfill({ json: { enabled: false } }));
});

test("Retry-After parsing uses real finite durations and server HTTP-date", () => {
  expect(retryAfterSeconds("1200")).toBe(1200);
  expect(retryAfterSeconds("1.2")).toBe(2);
  expect(retryAfterSeconds("Thu, 05 Nov 2026 01:20:00 GMT", "Thu, 05 Nov 2026 01:00:00 GMT")).toBe(1200);
  for (const value of [undefined, "", "Infinity", "NaN", "-1", "invalid", "1e99"])
    expect(retryAfterSeconds(value)).toBe(0);
  const result = authError({ isAxiosError: true, response: { status: 429, headers: {}, data: {} } }, "fallback");
  expect(result.retryAfter).toBe(0);
  expect(result.message).not.toContain("60");
});

test("register obeys actual 429 wait and allows a manual retry after expiry", async ({ page }) => {
  let count = 0;
  await page.route("**/api/auth/register", route => {
    count++;
    return count === 1
      ? route.fulfill({ status: 429, headers: { "Retry-After": "2" }, json: { detail: "limited" } })
      : route.fulfill({ status: 409, json: { detail: "Username is already taken" } });
  });
  await page.goto("/register");
  await page.getByLabel("Tên người dùng", { exact: true }).fill("fixture");
  await page.getByLabel("Địa chỉ email", { exact: true }).fill("fixture@example.com");
  await page.getByLabel("Mật khẩu", { exact: true }).fill("FixturePassword1!");
  await page.getByLabel("Xác nhận mật khẩu", { exact: true }).fill("FixturePassword1!");
  await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("2 giây");
  await expect(page.getByRole("button", { name: /Thử lại sau/ })).toBeDisabled();
  expect(count).toBe(1);
  const submit = page.getByRole("button", { name: "Tạo tài khoản", exact: true });
  await expect(submit).toBeEnabled({ timeout: 5000 });
  expect(count).toBe(1);
  await submit.click();
  await expect(page.getByRole("alert")).toContainText("Tên người dùng đã được sử dụng");
  await expect(page.getByRole("alert")).not.toContainText("nhiều yêu cầu");
  expect(count).toBe(2);
});

for (const status of [409, 422, 500, 503]) {
  test(`register does not label HTTP ${status} as rate limiting`, async ({ page }) => {
    await page.route("**/api/auth/register", route => route.fulfill({
      status, json: { detail: status === 409 ? "Email is already registered" : [] },
    }));
    await page.goto("/register");
    await page.getByLabel("Tên người dùng", { exact: true }).fill("fixture");
    await page.getByLabel("Địa chỉ email", { exact: true }).fill("fixture@example.com");
    await page.getByLabel("Mật khẩu", { exact: true }).fill("FixturePassword1!");
    await page.getByLabel("Xác nhận mật khẩu", { exact: true }).fill("FixturePassword1!");
    await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
    await expect(page.getByRole("alert")).toBeVisible();
    await expect(page.getByRole("alert")).not.toContainText("nhiều yêu cầu");
  });
}

test("forgot-password shows the full hourly wait from Retry-After", async ({ page }) => {
  await page.route("**/api/auth/forgot-password", route => route.fulfill({
    status: 429, headers: { "Retry-After": "1200" }, json: { detail: "limited" },
  }));
  await page.goto("/forgot-password");
  await page.getByLabel("Email", { exact: true }).fill("fixture@example.com");
  await page.getByRole("button", { name: "Gửi liên kết đặt lại mật khẩu", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("1200 giây");
  await expect(page.getByRole("button", { name: /Gửi lại sau 1[12]\d\ds/ })).toBeDisabled();
});
