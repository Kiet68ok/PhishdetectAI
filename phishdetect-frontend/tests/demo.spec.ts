import { test, expect } from "@playwright/test";

test("guest scan, explicit presets, invalid input, cached explanation and complete account flow", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/url-scan");
  await page.getByRole("button", { name: /Địa chỉ IP làm máy chủ/ }).click();
  await expect(page.locator(".result-panel")).toHaveCount(0);
  await page.getByRole("button", { name: "Phân tích URL", exact: true }).click();
  const urlEngine = await (await page.request.get("/api/url-engine")).json();
  expect(urlEngine).toMatchObject({ provider: "c3_url", status: "ready" });
  await expect(page.locator(".result-panel")).toBeVisible({ timeout: 30000 });
  await expect(page.getByText("Đầu ra kênh URL", { exact: true })).toBeVisible();
  await expect(page.getByText("Đăng nhập rồi thực hiện lượt quét mới", { exact: false })).toBeVisible();
  await page.getByRole("textbox", { name: "URL cần kiểm tra" }).fill("https://example.com:invalid");
  await page.getByRole("button", { name: "Phân tích URL", exact: true }).click();
  await expect(page.getByText(/valid HTTP or HTTPS URL with a valid port/)).toBeVisible();

  const unique = Date.now();
  const email = `demo.${unique}@example.com`;
  await page.goto("/register");
  await page.locator('input[type="email"]').fill(email);
  await page.locator('input:not([type])').fill(`demo_${unique}`);
  await page.locator('input[type="password"]').nth(0).fill("DemoPass123!");
  await page.locator('input[type="password"]').nth(1).fill("DemoPass123!");
  const registeredResponse = page.waitForResponse(response => response.url().endsWith('/api/auth/register') && response.request().method() === 'POST');
  await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
  const registered = await (await registeredResponse).json();
  await test.info().attach('created-test-account', {
    body: JSON.stringify({ id: registered.id, email, username: `demo_${unique}` }), contentType: 'application/json',
  });
  await page.getByRole("link", { name: "Kích hoạt tài khoản demo" }).click();
  await expect(page.getByText("Email đã được xác minh.", { exact: false })).toBeVisible();
  await page.getByRole("link", { name: "Đến trang đăng nhập" }).click();
  await page.locator('input[type="email"]').fill(email);
  await page.locator('input[type="password"]').fill("DemoPass123!");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page).toHaveURL("/");
  await page.reload();
  await expect(page.getByRole("link", { name: "Lịch sử quét", exact: true })).toBeVisible();
  let expiredOnce = false;
  await page.route("**/api/history?*", async (route) => {
    if (!expiredOnce) { expiredOnce = true; await route.fulfill({ status: 401, json: { detail: "Session expired" } }); }
    else await route.continue();
  });
  await page.goto("/history");
  await expect(page.getByText("Không có lượt quét phù hợp")).toBeVisible();
  expect(expiredOnce).toBe(true);
  await page.unroute("**/api/history?*");
  await page.goto("/url-scan");
  await page.getByRole("textbox", { name: "URL cần kiểm tra" }).fill(`https://example.com/demo-${unique}`);
  await page.getByRole("button", { name: "Phân tích URL", exact: true }).click();
  await page.getByRole("tab", { name: "Bằng chứng" }).click();
  await expect(page.locator(".url-factors")).toBeVisible({ timeout: 30000 });
  await page.getByRole("button", { name: "Phân tích URL", exact: true }).click();
  await expect(page.getByText("Dùng kết quả từ bộ nhớ đệm", { exact: true })).toBeVisible();
  await page.getByRole("tab", { name: "Bằng chứng" }).click();
  await expect(page.getByText("Bằng chứng được lưu cùng kết quả trong bộ nhớ đệm", { exact: false })).toBeVisible();
  await page.screenshot({ path: "test-results/demo-result-desktop.png", fullPage: true });
  await page.getByText("Thêm nhận xét (không bắt buộc)", { exact: true }).click();
  await page.getByLabel("Nhận xét phản hồi", { exact: true }).fill("Browser integration review: please check this verdict.");
  await page.getByRole("button", { name: /Báo cáo (bỏ sót mối đe dọa|cảnh báo nhầm)/ }).click();
  await expect(page.getByText("Đã ghi nhận phản hồi.")).toBeVisible();
  await page.getByRole("link", { name: "Phản hồi của tôi", exact: true }).click();
  await page.getByRole("link", { name: "Xem lượt quét" }).click();
  await expect(page.locator(".report-input-strip").getByText(`https://example.com/demo-${unique}`, { exact: true })).toBeVisible();
  await page.goto("/history");
  page.on("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Xóa lượt quét" }).first().click();
  await expect(page.getByRole("button", { name: "Xóa lượt quét" })).toHaveCount(1);
  await page.getByRole("button", { name: "Xóa lượt quét" }).click();
  await expect(page.getByText("Không có lượt quét phù hợp")).toBeVisible();
  await page.goto("/email-scan");
  const engine = await (await page.request.get("/api/email-engine")).json();
  if (engine.status === "ready") {
    await page.getByRole("button", { name: /Ví dụ email hóa đơn/ }).click();
    await page.getByRole("button", { name: "Phân tích email", exact: true }).click();
    await expect(page.locator(".result-panel")).toBeVisible();
  } else {
    await expect(page.getByText("Chưa kết nối", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Phân tích email", exact: true })).toBeDisabled();
  }
  await page.goto("/extension");
  await expect(page.getByRole("heading", { name: "Tải tiện ích từ thư mục dự án" })).toBeVisible();
  await page.goto("/profile");
  await page.locator('input[type="password"]').nth(0).fill("DemoPass123!");
  await page.locator('input[type="password"]').nth(1).fill("UpdatedPass123!");
  await page.locator('input[type="password"]').nth(2).fill("UpdatedPass123!");
  await page.getByRole("button", { name: "Cập nhật mật khẩu", exact: true }).click();
  await expect(page.getByText("Đổi mật khẩu thành công.")).toBeVisible();
  await page.getByRole("button", { name: "Đăng xuất", exact: true }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto("/history");
  await expect(page).toHaveURL(/\/login$/);
  await page.locator('input[type="email"]').fill(email);
  await page.locator('input[type="password"]').fill("UpdatedPass123!");
  await page.getByRole("button", { name: "Đăng nhập", exact: true }).click();
  await expect(page).toHaveURL(/\/history$/);
  expect(errors).toEqual([]);
});

test("missing page, mobile navigation, and unavailable API do not leave an empty screen", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/unknown");
  await expect(page.getByRole("heading", { name: "Không tìm thấy trang" })).toBeVisible();
  await page.getByRole("link", { name: "Quét URL", exact: true }).click();
  await page.route("**/api/check-url", (route) => route.abort());
  await page.getByRole("textbox", { name: "URL cần kiểm tra" }).fill("example.com");
  await page.getByRole("button", { name: "Phân tích URL", exact: true }).click();
  await expect(page.getByText("Không thể kết nối đến máy chủ.", { exact: false })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: "test-results/demo-mobile.png", fullPage: true });
});

test("admin failures are recoverable and all tabs show their empty state", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("phishdetect_refresh_token", "test-session"));
  await page.route("**/api/auth/refresh", (route) => route.fulfill({ json: { access_token: "test-token" } }));
  await page.route("**/api/auth/me", (route) => route.fulfill({ json: { id: "test-admin", email: "admin@example.com", username: "Admin", role: "admin", status: "active" } }));
  let failed = true;
  await page.route("**/api/admin/stats", (route) => failed ? route.fulfill({ status: 503, json: { detail: "Temporary service failure" } }) : route.fulfill({ json: { scans_last_24h: 0, phishing_detected_rate_pct: 0, cache_hit_ratio_pct: 0, mean_processing_time_ms: 0, pending_feedback_count: 0 } }));
  await page.route("**/api/admin/scan-history?*", (route) => route.fulfill({ json: { items: [], total: 0, page: 1, page_size: 20 } }));
  await page.route("**/api/feedback/admin*", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/admin/audit-logs?*", (route) => route.fulfill({ json: [] }));
  await page.goto("/admin");
  await expect(page.getByRole("alert")).toContainText("Temporary service failure");
  failed = false;
  await page.getByRole("button", { name: "Thử lại" }).click();
  await expect(page.getByText("Chưa ghi nhận lượt quét nào")).toBeVisible();
  await page.getByRole("button", { name: "Lịch sử quét toàn hệ thống" }).click();
  await expect(page.getByText("Không có lượt quét phù hợp")).toBeVisible();
  await page.getByRole("button", { name: "Phản hồi", exact: true }).click();
  await expect(page.getByText("Không có phản hồi ở trạng thái này")).toBeVisible();
  await page.getByRole("button", { name: "Nhật ký kiểm toán", exact: true }).click();
  await expect(page.getByText("Chưa có sự kiện kiểm toán")).toBeVisible();
});
