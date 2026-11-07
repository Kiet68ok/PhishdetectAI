import { expect, test } from "@playwright/test";

const origin = "http://127.0.0.1:18000";
test.use({ baseURL: origin, trace: "off", screenshot: "off", video: "off" });

test("real registration network keeps 409 separate and honors actual 429 Retry-After", async ({ page, request, context }) => {
  if (process.env.AUTH_MAILPIT_18000_CONFIRMED !== "1")
    throw new Error("Confirm the app runtime uses local Mailpit before enabling this test.");
  try {
    await context.route("**/*", route => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
    const suffix = `${Date.now()}_${Math.random().toString(36).slice(2, 9)}`;
    const username = `rate_browser_${suffix}`;
    const email = `rate-browser-${suffix}@example.com`;
    const password = `FixturePassword${suffix}Aa1!`;
    const fixture = await request.post(origin + "/api/auth/register", { data: {
      email: `rate-owner-${suffix}@example.com`, username, password, confirm_password: password,
    } });
    expect(fixture.status() === 201).toBe(true);
    await page.goto("/register");
    await page.getByLabel("Tên người dùng", { exact: true }).fill(username);
    await page.getByLabel("Địa chỉ email", { exact: true }).fill(email);
    await page.getByLabel("Mật khẩu", { exact: true }).fill(password);
    await page.getByLabel("Xác nhận mật khẩu", { exact: true }).fill(password);
    let pending = page.waitForResponse(response => new URL(response.url()).pathname === "/api/auth/register");
    await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
    expect((await pending).status() === 409).toBe(true);
    await expect(page.getByRole("alert")).toContainText("Tên người dùng đã được sử dụng");
    await page.getByLabel("Tên người dùng", { exact: true }).fill(`corrected_${suffix}`);
    pending = page.waitForResponse(response => new URL(response.url()).pathname === "/api/auth/register");
    await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
    expect((await pending).status() === 201).toBe(true);
    await expect(page.getByRole("heading", { name: "Kiểm tra email của bạn" })).toBeVisible();

    await page.goto("/register");
    await page.getByLabel("Tên người dùng", { exact: true }).fill(`again_${suffix}`);
    await page.getByLabel("Địa chỉ email", { exact: true }).fill(email);
    await page.getByLabel("Mật khẩu", { exact: true }).fill(password);
    await page.getByLabel("Xác nhận mật khẩu", { exact: true }).fill(password);
    pending = page.waitForResponse(response => new URL(response.url()).pathname === "/api/auth/register");
    await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
    const limited = await pending;
    const wait = Number(limited.headers()["retry-after"]);
    expect(limited.status() === 429 && Number.isFinite(wait) && wait > 0 && wait <= 60).toBe(true);
    await expect(page.getByRole("alert")).toContainText(`${wait} giây`);
    await expect(page.getByRole("button", { name: /Thử lại sau/ })).toBeDisabled();
    console.log(JSON.stringify({ registration_network: [409, 201, 429], retry_after_seconds: wait }));
  } catch {
    throw new Error("Local registration network check failed; sensitive diagnostics were suppressed.");
  }
});
