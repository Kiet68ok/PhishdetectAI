import { expect, test, type APIRequestContext } from "@playwright/test";

const origin = "http://127.0.0.1:18000";
const mailpit = "http://127.0.0.1:18026";

test.use({
  baseURL: origin,
  viewport: { width: 1280, height: 900 },
  trace: "off",
  screenshot: "off",
  video: "off",
});

async function capturedLink(request: APIRequestContext, email: string, path: "verify-email" | "reset-password") {
  let link = "";
  const pattern = new RegExp(`http://127\\.0\\.0\\.1:18000/${path}#token=[A-Za-z0-9_-]{43}`);
  await expect.poll(async () => {
    const search = await request.get(`${mailpit}/api/v1/search`, { params: { query: `to:${email}` } });
    if (!search.ok()) return false;
    const result = await search.json();
    for (const item of result.messages ?? []) {
      if (typeof item.ID !== "string") continue;
      const response = await request.get(`${mailpit}/api/v1/message/${encodeURIComponent(item.ID)}`);
      if (!response.ok()) continue;
      const message = await response.json();
      const candidate = typeof message.Text === "string" ? message.Text.match(pattern)?.[0] : undefined;
      if (candidate) {
        link = candidate;
        return true;
      }
    }
    return false;
  }, { timeout: 20000, intervals: [250, 500, 1000] }).toBe(true);
  return link;
}

test("real browser registration and password recovery use local Mailpit", async ({ page, request, context }) => {
  test.setTimeout(120000);
  // The operator must inspect the backend runtime before opting in. Mailpit
  // availability alone cannot prove that the app is configured to send there.
  if (process.env.AUTH_MAILPIT_18000_CONFIRMED !== "1") {
    throw new Error("Confirm the app runtime uses local Mailpit before enabling this test.");
  }

  try {
    await context.route("**/*", route => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
    const preflight = await request.get(`${mailpit}/api/v1/messages`);
    expect(preflight.ok()).toBe(true);
    const mailbox = await preflight.json();
    expect(Array.isArray(mailbox.messages)).toBe(true);

    const fixture = `browser_mail_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
    const email = `${fixture}@example.com`;
    const password = `BrowserOriginal${Date.now()}A!`;
    const newPassword = `BrowserReplacement${Date.now()}B!`;

    await page.goto("/register");
    await page.getByLabel("Tên người dùng", { exact: true }).fill(fixture);
    await page.getByLabel("Địa chỉ email", { exact: true }).fill(email);
    await page.getByLabel("Mật khẩu", { exact: true }).fill(password);
    await page.getByLabel("Xác nhận mật khẩu", { exact: true }).fill(password);
    const registrationResponse = page.waitForResponse(response => new URL(response.url()).pathname === "/api/auth/register" && response.request().method() === "POST");
    await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
    const registered = await registrationResponse;
    expect(registered.status() === 201).toBe(true);
    const registration = await registered.json();
    expect(registration.delivery_status === "sent").toBe(true);
    await expect(page.getByRole("heading", { name: "Kiểm tra email của bạn" })).toBeVisible();

    let verificationLink = await capturedLink(request, email, "verify-email");
    await page.goto(verificationLink);
    verificationLink = "";
    await expect.poll(() => new URL(page.url()).hash.length === 0).toBe(true);
    await page.getByRole("button", { name: "Xác minh email", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Xác minh email thành công" })).toBeVisible();
    await page.getByRole("link", { name: "Đến trang đăng nhập", exact: true }).click();
    await page.getByLabel("Email", { exact: true }).fill(email);
    await page.getByLabel("Mật khẩu", { exact: true }).fill(password);
    const firstLoginResponse = page.waitForResponse(response => new URL(response.url()).pathname === "/api/auth/login" && response.request().method() === "POST");
    await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
    expect((await firstLoginResponse).status() === 200).toBe(true);
    await expect(page.getByRole("link", { name: "Hồ sơ của tôi", exact: true })).toBeVisible();
    await page.locator(".sidebar-bottom").getByRole("button", { name: "Đăng xuất", exact: true }).click();
    await expect.poll(() => new URL(page.url()).pathname === "/login").toBe(true);

    await page.getByRole("link", { name: "Quên mật khẩu?", exact: true }).click();
    await page.getByLabel("Email", { exact: true }).fill(email);
    const forgotResponse = page.waitForResponse(response => new URL(response.url()).pathname === "/api/auth/forgot-password" && response.request().method() === "POST");
    await page.getByRole("button", { name: "Gửi liên kết đặt lại mật khẩu", exact: true }).click();
    expect((await forgotResponse).status() === 202).toBe(true);
    await expect(page.getByRole("status")).toContainText("Nếu email");

    let resetLink = await capturedLink(request, email, "reset-password");
    await page.goto(resetLink);
    resetLink = "";
    await expect.poll(() => new URL(page.url()).hash.length === 0).toBe(true);
    await page.getByLabel("Mật khẩu mới", { exact: true }).fill(newPassword);
    await page.getByLabel("Xác nhận mật khẩu mới", { exact: true }).fill(newPassword);
    const resetResponse = page.waitForResponse(response => new URL(response.url()).pathname === "/api/auth/reset-password" && response.request().method() === "POST");
    await page.getByRole("button", { name: "Lưu mật khẩu mới", exact: true }).click();
    expect((await resetResponse).status() === 204).toBe(true);
    await expect(page.getByRole("heading", { name: "Đã đặt lại mật khẩu" })).toBeVisible();
    await page.getByRole("link", { name: "Đến trang đăng nhập", exact: true }).click();
    await page.getByLabel("Email", { exact: true }).fill(email);
    await page.getByLabel("Mật khẩu", { exact: true }).fill(newPassword);
    const newLoginResponse = page.waitForResponse(response => new URL(response.url()).pathname === "/api/auth/login" && response.request().method() === "POST");
    await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
    expect((await newLoginResponse).status() === 200).toBe(true);
    await expect(page.getByRole("link", { name: "Hồ sơ của tôi", exact: true })).toBeVisible();
    await page.locator(".sidebar-bottom").getByRole("button", { name: "Đăng xuất", exact: true }).click();
    await expect.poll(() => new URL(page.url()).pathname === "/login").toBe(true);
  } catch {
    // Discard Playwright call logs which could contain a one-time link or form
    // values. No trace, screenshot, video, message body, or credential is saved.
    throw new Error("Local Mailpit browser authentication flow failed; sensitive diagnostics were suppressed.");
  }
});
