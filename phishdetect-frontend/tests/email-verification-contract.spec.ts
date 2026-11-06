import { expect, test, type Page } from "@playwright/test";

const token = "a".repeat(43);

async function guest(page: Page) {
  await page.route("**/health", route => route.fulfill({ json: { status: "ok" } }));
  await page.route("**/api/auth/google/status", route => route.fulfill({ json: { enabled: false } }));
}

test("registration follows RegistrationOut and never exposes a demo activation", async ({ page }) => {
  await guest(page);
  let requestBody: unknown;
  await page.route("**/api/auth/register", route => {
    expect(route.request().method()).toBe("POST");
    requestBody = route.request().postDataJSON();
    return route.fulfill({ status: 201, json: {
      id: "registration-fixture", email: "reviewer@example.com", username: "Reviewer", role: "user",
      status: "pending", has_password: true, created_at: "2026-11-07T00:00:00Z",
      delivery_status: "sent", resend_after_seconds: 60,
    } });
  });

  await page.goto("/register");
  await page.getByLabel("Email", { exact: true }).fill("reviewer@example.com");
  await page.getByLabel("Tên người dùng", { exact: true }).fill("Reviewer");
  await page.getByLabel("Mật khẩu", { exact: true }).fill("Password1!");
  await page.getByLabel("Xác nhận mật khẩu", { exact: true }).fill("Password1!");
  await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();

  await expect(page).toHaveURL(/\/verification-pending$/);
  await expect(page.getByRole("heading", { name: "Kiểm tra email của bạn" })).toBeVisible();
  await expect(page.getByText("reviewer@example.com", { exact: true })).toBeVisible();
  await expect(page.getByText("Kích hoạt tài khoản demo")).toHaveCount(0);
  expect(requestBody).toEqual({
    email: "reviewer@example.com", username: "Reviewer", password: "Password1!", confirm_password: "Password1!",
  });
});

test("verification reads a fragment, removes it, and sends exactly one POST body", async ({ page }) => {
  await guest(page);
  let requests = 0;
  await page.route("**/api/auth/verify-email", route => {
    requests += 1;
    expect(route.request().method()).toBe("POST");
    expect(route.request().url()).not.toContain("token=");
    expect(route.request().postDataJSON()).toEqual({ token });
    return route.fulfill({ json: { message: "verified" } });
  });

  await page.goto(`/verify-email#token=${token}`);
  await expect(page).toHaveURL(/\/verify-email$/);
  await expect(page.getByRole("button", { name: "Xác minh email" })).toBeVisible();
  expect(await page.evaluate(() => ({ hash: location.hash, storedToken: localStorage.getItem("token") }))).toEqual({ hash: "", storedToken: null });
  expect(requests).toBe(0);

  await page.getByRole("button", { name: "Xác minh email" }).click();
  await expect(page.getByRole("status")).toContainText("Địa chỉ email đã được xác nhận");
  expect(requests).toBe(1);
});

test("verification handles missing, expired, and network-failure links without duplicate requests", async ({ page }) => {
  await guest(page);
  let calls = 0;
  await page.route("**/api/auth/verify-email", route => {
    calls += 1;
    return route.fulfill({ status: 410, json: { detail: "Liên kết đã hết hạn. Hãy yêu cầu gửi lại email xác minh." } });
  });

  await page.goto("/verify-email");
  await expect(page.getByRole("alert")).toContainText("Liên kết xác minh chưa đầy đủ");
  expect(calls).toBe(0);

  await page.goto(`/verify-email#token=${token}`);
  await page.getByRole("button", { name: "Xác minh email" }).click();
  await expect(page.getByRole("alert")).toContainText("Liên kết đã hết hạn");
  expect(calls).toBe(1);

  await page.route("**/api/auth/verify-email", route => route.abort("failed"));
  await page.goto(`/verify-email#token=${token}`);
  await page.getByRole("button", { name: "Xác minh email" }).click();
  await expect(page.getByRole("alert")).toContainText("Không thể kết nối đến máy chủ");
});

test("resend stays on the pending page and preserves the backend's generic response", async ({ page }) => {
  await guest(page);
  let requests = 0;
  await page.route("**/api/auth/resend-verification", route => {
    requests += 1;
    expect(route.request().method()).toBe("POST");
    expect(route.request().postDataJSON()).toEqual({ email: "reviewer@example.com" });
    return route.fulfill({ status: 202, json: {
      message: "Yêu cầu đã được tiếp nhận. Hãy kiểm tra cả thư mục Spam.", resend_after_seconds: 60,
    } });
  });

  await page.goto("/verification-pending");
  await page.getByLabel("Email đã đăng ký", { exact: true }).fill("reviewer@example.com");
  await page.getByRole("button", { name: "Gửi lại email xác minh" }).click();
  await expect(page.getByRole("status")).toContainText("Yêu cầu đã được tiếp nhận");
  await expect(page.getByRole("button", { name: /Gửi lại sau 60s/ })).toBeDisabled();
  expect(requests).toBe(1);
});

test("resend honors the backend Retry-After cooldown", async ({ page }) => {
  await guest(page);
  await page.route("**/api/auth/resend-verification", route => route.fulfill({
    status: 429,
    headers: { "Retry-After": "17" },
    json: { detail: "Bạn đã gửi quá nhiều yêu cầu. Vui lòng thử lại sau 17 giây." },
  }));

  await page.goto("/verification-pending");
  await page.getByLabel("Email đã đăng ký", { exact: true }).fill("reviewer@example.com");
  await page.getByRole("button", { name: "Gửi lại email xác minh" }).click();
  await expect(page.getByRole("alert")).toContainText("quá nhiều yêu cầu");
  await expect(page.getByRole("button", { name: /Gửi lại sau 17s/ })).toBeDisabled();
});

test("pending password account is guided to resend without affecting Google login", async ({ page }) => {
  await guest(page);
  await page.route("**/api/auth/login", route => route.fulfill({ status: 403, json: { detail: "Account is pending" } }));

  await page.goto("/login");
  await page.getByLabel("Email", { exact: true }).fill("reviewer@example.com");
  await page.getByLabel("Mật khẩu", { exact: true }).fill("Password1!");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();

  await expect(page.getByRole("alert")).toContainText("chưa xác minh email");
  const resend = page.getByRole("link", { name: "Gửi lại email xác minh" });
  await expect(resend).toBeVisible();
  await resend.click();
  await expect(page).toHaveURL(/\/verification-pending$/);
  await expect(page.getByLabel("Email đã đăng ký", { exact: true })).toHaveValue("reviewer@example.com");
});
