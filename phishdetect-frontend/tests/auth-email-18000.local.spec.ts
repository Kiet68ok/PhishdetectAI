import { expect, test } from "@playwright/test";

const origin = "http://127.0.0.1:18000";

test.use({ baseURL: origin, trace: "off", screenshot: "off", video: "off" });

test.beforeEach(async ({ context }) => {
  await context.route("**/*", route => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
  await context.route("**/api/auth/google/status", route => route.fulfill({ json: { enabled: false } }));
});

for (const deliveryStatus of ["sent", "failed"] as const) {
  test(`registration reports transport ${deliveryStatus} without promising inbox delivery (mock)`, async ({ page }) => {
    await page.route("**/api/auth/register", route => route.fulfill({ status: 201, json: {
      email: "fixture@example.com", delivery_status: deliveryStatus, resend_after_seconds: 60,
    } }));
    await page.goto("/register");
    await page.getByLabel("Tên người dùng", { exact: true }).fill("fixture");
    await page.getByLabel("Địa chỉ email", { exact: true }).fill("fixture@example.com");
    await page.getByLabel("Mật khẩu", { exact: true }).fill("FixturePassword1!");
    await page.getByLabel("Xác nhận mật khẩu", { exact: true }).fill("FixturePassword1!");
    await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
    if (deliveryStatus === "sent") {
      await expect(page.getByRole("heading", { name: "Kiểm tra email của bạn" })).toBeVisible();
      await expect(page.getByText("Trạng thái này chưa xác nhận email đã đến hộp thư của bạn.", { exact: false })).toBeVisible();
    } else {
      await expect(page.getByRole("heading", { name: "Chưa gửi được email xác minh" })).toBeVisible();
      await expect(page.getByText("Dịch vụ gửi thư đã tiếp nhận email xác minh.", { exact: false })).toHaveCount(0);
    }
    await expect(page.getByRole("button", { name: /Gửi lại sau/ })).toBeDisabled();
    await expect(page.getByText("Email đã gửi thành công", { exact: false })).toHaveCount(0);
  });
}

test("resend respects Retry-After and reports request acceptance only (mock)", async ({ page }) => {
  let requests = 0;
  await page.route("**/api/auth/resend-verification", route => {
    requests++;
    return requests === 1
      ? route.fulfill({ status: 429, headers: { "Retry-After": "2" }, json: { detail: "limited" } })
      : route.fulfill({ status: 202, json: {
        message: "Yêu cầu đã được tiếp nhận. Nếu tài khoản đủ điều kiện, hệ thống sẽ xử lý email xác minh.",
        resend_after_seconds: 60,
      } });
  });
  await page.goto("/verification-pending");
  await page.getByLabel("Email đăng ký", { exact: true }).fill("fixture@example.com");
  await page.getByRole("button", { name: "Gửi lại email xác minh", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("nhiều yêu cầu");
  await expect(page.getByRole("button", { name: /Gửi lại sau/ })).toBeDisabled();
  expect(requests).toBe(1);
  await expect(page.getByRole("button", { name: "Gửi lại email xác minh", exact: true })).toBeEnabled({ timeout: 5000 });
  await page.getByRole("button", { name: "Gửi lại email xác minh", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Yêu cầu đã được tiếp nhận");
  await expect(page.getByRole("button", { name: /Gửi lại sau/ })).toBeDisabled();
  await expect(page.getByText("Email đã gửi thành công", { exact: false })).toHaveCount(0);
  expect(requests).toBe(2);
});
