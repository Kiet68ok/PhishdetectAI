import { expect, test } from "@playwright/test";

const origin = "http://127.0.0.1:18000";
test.use({ baseURL: origin, viewport: { width: 1280, height: 900 }, trace: "off", screenshot: "off", video: "off" });

test.beforeEach(async ({ context }) => {
  await context.route("**/*", route => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
});

test("forgot-password response is generic and reset token stays out of the visible URL", async ({ page }) => {
  let forgotBody: unknown;
  let resetBody: unknown;
  await page.route("**/api/auth/forgot-password", route => {
    forgotBody = route.request().postDataJSON();
    return route.fulfill({ status: 202, json: {
      message: "Nếu email đã được đăng ký bằng mật khẩu PhishDetect và dịch vụ gửi thư khả dụng, chúng tôi sẽ gửi hướng dẫn đặt lại mật khẩu.",
      retry_after_seconds: 60,
    } });
  });
  await page.route("**/api/auth/reset-password", route => {
    resetBody = route.request().postDataJSON();
    return route.fulfill({ status: 204 });
  });

  await page.goto("/forgot-password");
  await expect(page.getByRole("heading", { name: "Quên mật khẩu?" })).toBeVisible();
  await page.getByLabel("Email", { exact: true }).fill("fixture@example.com");
  await page.getByRole("button", { name: "Gửi liên kết đặt lại mật khẩu" }).click();
  await expect(page.getByRole("status")).toContainText("Nếu email đã được đăng ký bằng mật khẩu PhishDetect");
  await expect(page.getByText("Để bảo vệ tài khoản, phản hồi này không xác nhận email", { exact: false })).toBeVisible();
  expect(forgotBody).toEqual({ email: "fixture@example.com" });
  await expect(page.getByRole("button", { name: /Gửi lại sau 60s/ })).toBeDisabled();

  const token = "A".repeat(43);
  await page.goto(`/reset-password#token=${token}`);
  await expect(page).toHaveURL(origin + "/reset-password");
  await expect(page.getByText(token, { exact: true })).toHaveCount(0);
  await page.getByLabel("Mật khẩu mới", { exact: true }).fill("FixtureNewPassword2!");
  await page.getByLabel("Xác nhận mật khẩu mới", { exact: true }).fill("FixtureNewPassword2!");
  await page.getByRole("button", { name: "Lưu mật khẩu mới" }).click();
  await expect(page.getByRole("heading", { name: "Đã đặt lại mật khẩu" })).toBeVisible();
  await expect(page.getByText(/refresh token/)).toHaveCount(0);
  expect(resetBody).toEqual({ token, new_password: "FixtureNewPassword2!", confirm_password: "FixtureNewPassword2!" });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("password validation keeps a valid reset link actionable", async ({ page }) => {
  let resetRequests = 0;
  await page.route("**/api/auth/reset-password", route => {
    resetRequests++;
    return route.fulfill({ status: 204 });
  });
  await page.goto("/reset-password#token=" + "A".repeat(43));
  await page.getByLabel("Mật khẩu mới", { exact: true }).fill("weak");
  await page.getByLabel("Xác nhận mật khẩu mới", { exact: true }).fill("weak");
  await page.getByRole("button", { name: "Lưu mật khẩu mới" }).click();
  await expect(page.getByRole("alert")).toContainText("ít nhất 8 ký tự");
  await expect(page.getByRole("heading", { name: "Đặt lại mật khẩu", exact: true })).toBeVisible();
  await expect(page.getByText("Liên kết có thể không hợp lệ", { exact: false })).toHaveCount(0);

  await page.getByLabel("Mật khẩu mới", { exact: true }).fill("FixtureNewPassword2!");
  await page.getByLabel("Xác nhận mật khẩu mới", { exact: true }).fill("FixtureOtherPassword3!");
  await page.getByRole("button", { name: "Lưu mật khẩu mới" }).click();
  await expect(page.getByRole("alert")).toContainText("Mật khẩu xác nhận không khớp");
  expect(resetRequests).toBe(0);

  await page.getByLabel("Xác nhận mật khẩu mới", { exact: true }).fill("FixtureNewPassword2!");
  await page.getByRole("button", { name: "Lưu mật khẩu mới" }).click();
  await expect(page.getByRole("heading", { name: "Đã đặt lại mật khẩu" })).toBeVisible();
  expect(resetRequests).toBe(1);
});

test("a missing reset token cannot submit a password", async ({ page }) => {
  await page.goto("/reset-password");
  await expect(page.getByRole("heading", { name: "Liên kết đặt lại mật khẩu không hợp lệ" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Lưu mật khẩu mới" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Yêu cầu liên kết mới" })).toBeVisible();
});
