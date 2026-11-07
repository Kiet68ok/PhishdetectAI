import { expect, test, type Page } from "@playwright/test";

const verificationToken = "a".repeat(43);
const createdAt = "2026-11-07T00:00:00Z";
const scanId = "11111111-1111-4111-8111-111111111111";
const user = {
  id: "demo-user", username: "Demo reviewer", email: "reviewer@example.com",
  role: "user", status: "active", has_password: true, created_at: createdAt,
};
const scanResult = {
  scan_id: scanId, scan_type: "url", result_label: "suspicious", confidence_score: 0.62,
  risk_level: "medium", detection_method: "c3_url", model_version: "c3-url-fixture",
  processing_time_ms: 12, created_at: createdAt, input_data: "https://example.com/verify-account",
  shap_status: "completed", can_feedback: true,
};

type MockState = {
  unexpected: string[];
  urlMode: "success" | "network";
  adminStatsFails: boolean;
};

/**
 * The former demo test sent scans and registrations to whatever backend was
 * listening on localhost. Keep the UI coverage, but make every API response
 * deterministic so this file is safe to run in CI and on developer machines.
 */
async function mockApi(page: Page, signedIn = false, role: "user" | "admin" = "user"): Promise<MockState> {
  if (signedIn) {
    await page.addInitScript(() => localStorage.setItem("phishdetect_refresh_token", "demo-refresh-token"));
  }

  const state: MockState = { unexpected: [], urlMode: "success", adminStatsFails: true };
  await page.route("**/health", route => route.fulfill({ json: { status: "ok" } }));
  // Do not use **/api/**: Vite source modules include /src/api/... too.
  await page.route(/^https?:\/\/[^/]+\/api\//, async route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;

    if (path === "/api/auth/google/status") return route.fulfill({ json: { enabled: false } });
    if (path === "/api/auth/google/linked") return route.fulfill({ json: { enabled: false, linked: false, has_password: true } });
    if (path === "/api/url-engine") return route.fulfill({ json: { provider: "c3_url", default_model: "c3-url", status: "ready", message: "C3 URL channel connected." } });
    if (path === "/api/email-engine") return route.fulfill({ json: { provider: "c3", default_model: "c3-ft", status: "ready", message: "C3-Phish is connected." } });
    if (path === "/api/check-url") {
      if (state.urlMode === "network") return route.abort("failed");
      const payload = request.postDataJSON() as { url?: string };
      if (payload.url?.includes(":invalid")) return route.fulfill({ status: 422, json: { detail: [{ msg: "Invalid URL port" }] } });
      return route.fulfill({ json: { ...scanResult, input_data: payload.url ?? scanResult.input_data } });
    }
    if (path === "/api/auth/register") {
      expect(request.method()).toBe("POST");
      return route.fulfill({ status: 201, json: {
        ...user, id: "pending-user", status: "pending", delivery_status: "sent", resend_after_seconds: 60,
      } });
    }
    if (path === "/api/auth/verify-email") {
      expect(request.method()).toBe("POST");
      expect(request.postDataJSON()).toEqual({ token: verificationToken });
      return route.fulfill({ json: { message: "Xác minh email thành công. Bạn có thể đăng nhập." } });
    }
    if (path === "/api/auth/resend-verification") {
      return route.fulfill({ status: 202, json: { message: "Yêu cầu đã được tiếp nhận.", resend_after_seconds: 60 } });
    }
    if (path === "/api/auth/login") {
      return route.fulfill({ json: { access_token: "demo-access-token", refresh_token: "demo-refresh-token", token_type: "bearer", expires_in_hours: 8 } });
    }
    if (path === "/api/auth/refresh") return route.fulfill({ json: { access_token: "demo-access-token" } });
    if (path === "/api/auth/me") return route.fulfill({ json: { ...user, role } });
    if (path === "/api/auth/logout") return route.fulfill({ status: 204 });
    if (path === "/api/history") return route.fulfill({ json: { items: [], total: 0, page: 1, page_size: 20 } });
    if (path === "/api/admin/stats") {
      if (state.adminStatsFails) return route.fulfill({ status: 503, json: { detail: "Temporary service failure" } });
      return route.fulfill({ json: { scans_last_24h: 0, phishing_detected_rate_pct: 0, cache_hit_ratio_pct: 0, mean_processing_time_ms: 0, pending_feedback_count: 0 } });
    }
    if (path === "/api/admin/scan-history") return route.fulfill({ json: { items: [], total: 0, page: 1, page_size: 20 } });
    if (path === "/api/feedback/admin" || path === "/api/admin/audit-logs") return route.fulfill({ json: [] });

    state.unexpected.push(`${request.method()} ${path}`);
    return route.fulfill({ status: 501, json: { detail: "Unexpected request in isolated demo test" } });
  });
  return state;
}

test("guest URL scan and verified account flow use only mocked APIs", async ({ page }) => {
  const state = await mockApi(page);
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));

  await page.goto("/url-scan");
  await page.getByRole("button", { name: /Địa chỉ IP làm máy chủ/ }).click();
  await expect(page.locator(".result-panel")).toHaveCount(0);
  await page.getByRole("button", { name: "Phân tích URL", exact: true }).click();
  await expect(page.locator(".result-panel")).toBeVisible();
  await expect(page.getByText("ĐÁNG NGỜ", { exact: true })).toBeVisible();

  await page.getByRole("textbox", { name: "URL cần kiểm tra" }).fill("https://example.com:invalid");
  await page.getByRole("button", { name: "Phân tích URL", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("Invalid URL port");

  await page.goto("/register");
  await page.getByLabel("Email", { exact: true }).fill("reviewer@example.com");
  await page.getByLabel("Tên người dùng", { exact: true }).fill("Demo reviewer");
  await page.getByLabel("Mật khẩu", { exact: true }).fill("DemoPass123!");
  await page.getByLabel("Xác nhận mật khẩu", { exact: true }).fill("DemoPass123!");
  await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
  await expect(page).toHaveURL(/\/verification-pending$/);
  await expect(page.getByText("Kích hoạt tài khoản demo")).toHaveCount(0);

  await page.goto(`/verify-email#token=${verificationToken}`);
  await expect(page).toHaveURL(/\/verify-email$/);
  await page.getByRole("button", { name: "Xác minh email", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Địa chỉ email đã được xác nhận");
  await page.getByRole("link", { name: "Đến trang đăng nhập" }).click();
  await page.getByLabel("Email", { exact: true }).fill("reviewer@example.com");
  await page.getByLabel("Mật khẩu", { exact: true }).fill("DemoPass123!");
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
  await expect(page.getByRole("heading", { name: "Cài đặt trong 7 bước" })).toBeVisible();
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
  const state = await mockApi(page);
  state.urlMode = "network";
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/unknown");
  await expect(page.getByRole("heading", { name: "Không tìm thấy trang" })).toBeVisible();
  await page.getByRole("link", { name: "Quét URL", exact: true }).click();
  await page.getByRole("textbox", { name: "URL cần kiểm tra" }).fill("example.com");
  await page.getByRole("button", { name: "Phân tích URL", exact: true }).click();
  await expect(page.getByText("Không thể kết nối đến máy chủ.", { exact: false })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  expect(state.unexpected).toEqual([]);
});

test("admin failures are recoverable and all tabs show their empty state", async ({ page }) => {
  const state = await mockApi(page, true, "admin");
  await page.goto("/admin");
  await expect(page.getByRole("alert")).toContainText("Temporary service failure");
  state.adminStatsFails = false;
  await page.getByRole("button", { name: "Thử lại" }).click();
  await expect(page.getByText("Chưa ghi nhận lượt quét nào")).toBeVisible();
  await page.getByRole("button", { name: "Lịch sử quét toàn hệ thống" }).click();
  await expect(page.getByText("Không có lượt quét phù hợp")).toBeVisible();
  await page.getByRole("button", { name: "Phản hồi", exact: true }).click();
  await expect(page.getByText("Không có phản hồi ở trạng thái này")).toBeVisible();
  await page.getByRole("button", { name: "Nhật ký kiểm toán", exact: true }).click();
  await expect(page.getByText("Chưa có sự kiện kiểm toán")).toBeVisible();
  expect(state.unexpected).toEqual([]);
});
