import { test, expect, type Page } from "@playwright/test";

const scanId = "11111111-1111-4111-8111-111111111111";
const result = {
  scan_id: scanId, scan_type: "url", result_label: "suspicious", confidence_score: 0.45,
  risk_level: "medium", detection_method: "ml", model_version: "mock-heuristic-v0.1-url",
  processing_time_ms: 12, created_at: "2026-09-25T10:30:00Z", shap_status: "completed", can_feedback: true,
  input_data: "https://example.com/verify-account",
};
const row = { ...result, id: scanId, input_preview: result.input_data, source: "web" };
const feedback = { id: "feedback-1", scan_id: scanId, user_id: "user-1", feedback_type: "false_positive", status: "new", comment: "Please review this demo result.", created_at: result.created_at, resolution_note: null };

async function mockAPI(page: Page, signedIn = false) {
  if (signedIn) await page.addInitScript(() => localStorage.setItem("phishdetect_refresh_token", "ui-test"));
  await page.route("**/health", route => route.fulfill({ json: { status: "ok" } }));
  await page.route("**/api/**", async route => {
    const url = new URL(route.request().url());
    if (!url.pathname.startsWith("/api/")) { await route.continue(); return; }
    let json: unknown = {};
    if (url.pathname === "/api/url-engine") { await route.fulfill({ json: { provider: "c3_url", default_model: "c3-url", status: "ready", message: "C3 URL channel connected." } }); return; }
    if (url.pathname === "/api/email-engine") { await route.fulfill({ json: { provider: "c3", default_model: "c3-ft", status: "ready", message: "C3-Phish is connected." } }); return; }
    if (url.pathname.endsWith("/refresh")) json = { access_token: "ui-test-token" };
    else if (url.pathname.endsWith("/me")) json = { id: "user-1", username: "Demo reviewer", email: "reviewer@example.com", role: "admin", status: "active", created_at: result.created_at };
    else if (url.pathname.endsWith("/check-url") || url.pathname.endsWith("/check-email") || url.pathname.startsWith("/api/scan/")) json = result;
    else if (url.pathname.startsWith("/api/explain/")) json = { scan_id: scanId, status: "completed", explainer_type: "TreeExplainer(mock)", explanation_data: { base_value: 0, top_factors: [{ feature: "suspicious_keyword_count", shap_value: 0.2 }, { feature: "domain_entropy", shap_value: 0.1 }] } };
    else if (url.pathname === "/api/history" || url.pathname === "/api/admin/scan-history") json = { items: [row], total: 1, page: 1, page_size: 20 };
    else if (url.pathname === "/api/feedback/mine" || url.pathname === "/api/feedback/admin") json = [feedback];
    else if (url.pathname === "/api/admin/stats") json = { scans_last_24h: 1, phishing_detected_rate_pct: 0, cache_hit_ratio_pct: 0, mean_processing_time_ms: 12, pending_feedback_count: 1 };
    else if (url.pathname === "/api/admin/audit-logs") json = [{ id: 1, action: "user_login", actor_user_id: "user-1", resource_type: "user", resource_id: "user-1", outcome: "success", client_ip: "127.0.0.1", created_at: result.created_at }];
    else if (url.pathname.startsWith("/api/admin/scan-history/")) json = { ...row, user_id: "user-1", client_ip: "127.0.0.1" };
    else if (url.pathname === "/api/feedback") json = feedback;
    await route.fulfill({ json });
  });
}

test("reference dark theme, dashboard quick scan and scanner results stay consistent", async ({ page }) => {
  await mockAPI(page);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/");
  await expect(page.locator("body")).toHaveCSS("background-color", "rgb(8, 18, 40)");
  await expect(page.locator("body")).toHaveCSS("color", "rgb(238, 244, 255)");
  await expect(page.locator(".feature-card").first()).toHaveCSS("background-color", "rgb(14, 28, 56)");
  await page.screenshot({ path: "test-results/final-overview.png", fullPage: true });
  await page.getByRole("textbox", { name: "Quét nhanh URL" }).fill("https://example.com/verify-account");
  await page.getByRole("button", { name: "Phân tích", exact: true }).click();
  await expect(page.locator(".dashboard-result")).toContainText("ĐÁNG NGỜ");
  await page.getByRole("link", { name: "Phân tích URL" }).click();
  await page.getByRole("button", { name: /Địa chỉ IP làm máy chủ/ }).click();
  await expect(page.locator(".result-panel")).toHaveCount(0);
  await page.getByRole("button", { name: "Phân tích URL", exact: true }).click();
  await expect(page.locator(".result-panel")).toBeVisible();
  await expect(page.getByText("ĐÁNG NGỜ", { exact: true })).toBeVisible();
  await expect(page.getByRole("tabpanel", { name: "Tổng quan" }).getByText("Đăng nhập rồi thực hiện lượt quét mới", { exact: false })).toBeVisible();
  await page.screenshot({ path: "test-results/final-scan-result.png", fullPage: true });
});

test("extension download page exposes a safe Drive link and complete local install guide", async ({ page }) => {
  await mockAPI(page);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/extension");

  const download = page.getByRole("link", { name: "Tải Extension từ Google Drive" });
  await expect(download).toHaveAttribute("href", "https://drive.google.com/drive/folders/12os58wHqxoL9E-8mbc_cJXY5QqwhsDKz");
  await expect(download).toHaveAttribute("target", "_blank");
  await expect(download).toHaveAttribute("rel", /noopener/);
  await expect(download).toHaveAttribute("rel", /noreferrer/);
  await expect(page.getByRole("heading", { name: "Cài đặt trong 7 bước" })).toBeVisible();
  await expect(page.getByText("chrome://extensions", { exact: true })).toBeVisible();
  await expect(page.getByText("manifest.json", { exact: true }).first()).toBeVisible();
  await expect(page.getByText(/Chức năng quét yêu cầu kết nối đến/)).toBeVisible();
  await expect(page.getByText("Lưu ý về bản thử nghiệm", { exact: true })).toBeVisible();
  await expect(page.getByText("Không tìm thấy tệp manifest.json?", { exact: true })).toBeVisible();

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/extension");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("signed-in pages, explanation and feedback work in the redesigned layout", async ({ page }) => {
  await mockAPI(page, true);
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  for (const width of [1910, 820]) {
    await page.setViewportSize({ width, height: 960 });
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Phát hiện dấu hiệu lừa đảo trực tuyến" })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    if (width === 1910) await page.screenshot({ path: "test-results/reference-admin-dashboard.png", fullPage: true });
  }
  await page.setViewportSize({ width: 1440, height: 1000 });
  for (const path of ["/history", "/reports", "/profile", "/admin", "/admin?tab=history", "/admin?tab=feedback", "/admin?tab=audit"]) {
    await page.goto(path);
    await expect(page.locator("main h1")).toBeVisible();
    await expect(page.getByText("Đang khôi phục phiên đăng nhập...")).toHaveCount(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    if (path === "/admin") await page.screenshot({ path: "test-results/final-admin.png", fullPage: true });
  }
  await page.goto(`/scan/${scanId}`);
  await page.getByRole("tab", { name: "Bằng chứng" }).click();
  await expect(page.getByText("suspicious_keyword_count", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Báo cáo cảnh báo nhầm" }).click();
  await expect(page.getByText("Đã ghi nhận phản hồi.")).toBeVisible();
  expect(errors).toEqual([]);
});

test("mobile pages fit the viewport and results remain reachable", async ({ page }) => {
  await mockAPI(page, true);
  await page.setViewportSize({ width: 390, height: 844 });
  for (const path of ["/", "/url-scan", "/email-scan", "/history", "/reports", "/profile", "/extension", "/admin"]) {
    await page.goto(path);
    await expect(page.locator("main h1")).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), path).toBe(true);
  }
  await page.goto("/email-scan");
  await page.getByRole("button", { name: /Ví dụ email hóa đơn/ }).click();
  await page.getByRole("button", { name: "Phân tích email", exact: true }).click();
  await expect(page.locator(".result-panel")).toBeInViewport();
  await page.getByRole("tab", { name: "Bằng chứng" }).click();
  await expect(page.getByText("suspicious_keyword_count", { exact: true })).toBeVisible();
  await page.screenshot({ path: "test-results/final-mobile.png", fullPage: true });
});

test("login and registration retain readable forms on narrow screens", async ({ page }) => {
  await mockAPI(page);
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 });
    for (const path of ["/login", "/register"]) {
      await page.goto(path);
      await expect(page.locator("form")).toBeVisible();
      await expect(page.locator('button[type="submit"]')).toHaveCSS("background-color", "rgb(36, 92, 246)");
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      if (width === 1440 && path === "/login") await page.screenshot({ path: "test-results/final-login.png", fullPage: true });
    }
  }
});


test("temporary session failure is recoverable without losing the stored session", async ({ page }) => {
  await mockAPI(page, true);
  let unavailable = true;
  await page.route("**/api/auth/refresh", route => unavailable
    ? route.fulfill({ status: 503, json: { detail: "Temporarily unavailable" } })
    : route.fulfill({ json: { access_token: "recovered-token" } }));
  await page.goto("/history");
  await expect(page.getByRole("heading", { name: "Không thể khôi phục phiên đăng nhập" })).toBeVisible();
  expect(await page.evaluate(() => localStorage.getItem("phishdetect_refresh_token"))).toBe("ui-test");
  unavailable = false;
  await page.getByRole("button", { name: "Thử khôi phục phiên" }).click();
  await expect(page.getByRole("heading", { name: "Lịch sử quét cá nhân" })).toBeVisible();
});

test("expired sessions retry once and redirect to sign in when rejected", async ({ page }) => {
  await mockAPI(page, true);
  await page.goto("/url-scan");
  await expect(page.getByRole("link", { name: "Hồ sơ của tôi" })).toBeVisible();
  let refreshes = 0;
  await page.route("**/api/auth/refresh", route => { refreshes++; return route.fulfill({ json: { access_token: "still-rejected" } }); });
  await page.route("**/api/history?*", route => route.fulfill({ status: 401, json: { detail: "Session expired" } }));
  await page.getByRole("link", { name: "Lịch sử quét", exact: true }).click();
  await expect(page).toHaveURL(/\/login$/);
  expect(refreshes).toBe(1);
  expect(await page.evaluate(() => localStorage.getItem("phishdetect_refresh_token"))).toBeNull();
});

test("validation and network errors recover on the next scan", async ({ page }) => {
  await mockAPI(page);
  let attempt = 0;
  await page.route("**/api/check-url", route => {
    attempt++;
    if (attempt === 1) return route.fulfill({ status: 422, json: { detail: [{ msg: "Invalid URL port" }] } });
    if (attempt === 2) return route.abort();
    return route.fulfill({ json: result });
  });
  await page.goto("/url-scan");
  await page.getByRole("textbox", { name: "URL cần kiểm tra" }).fill("https://example.com:bad");
  await page.getByRole("button", { name: "Phân tích URL", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("Invalid URL port");
  await page.getByRole("textbox", { name: "URL cần kiểm tra" }).fill("https://example.com");
  await expect(page.getByRole("alert")).toHaveCount(0);
  await page.getByRole("button", { name: "Phân tích URL", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("Không thể kết nối đến máy chủ");
  await page.getByRole("button", { name: "Phân tích URL", exact: true }).click();
  await expect(page.locator(".result-panel")).toBeVisible();
});

test("detail and explanation failures can both be retried", async ({ page }) => {
  await mockAPI(page, true);
  let detailFailed = true;
  let explanationFailed = true;
  await page.route("**/api/scan/*", route => detailFailed ? route.fulfill({ status: 503, json: { detail: "Record temporarily unavailable" } }) : route.fulfill({ json: result }));
  await page.route("**/api/explain/*", route => explanationFailed ? route.fulfill({ status: 503, json: { detail: "Explanation temporarily unavailable" } }) : route.fulfill({ json: { status: "completed", explanation_data: { top_factors: [] } } }));
  await page.goto(`/scan/${scanId}`);
  await expect(page.getByRole("alert")).toContainText("Record temporarily unavailable");
  detailFailed = false;
  await page.getByRole("button", { name: "Thử lại", exact: true }).click();
  await page.getByRole("tab", { name: "Bằng chứng" }).click();
  await expect(page.getByRole("alert")).toContainText("Explanation temporarily unavailable");
  explanationFailed = false;
  await page.getByRole("button", { name: "Thử lại", exact: true }).click();
  await expect(page.getByText("Không ghi nhận dấu hiệu rủi ro nào góp phần vào kết quả.")).toBeVisible();
});

test("mobile admin expanded records fit and route changes reset scroll", async ({ page }) => {
  await mockAPI(page, true);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/admin?tab=history");
  await page.getByRole("button", { name: /example.com/ }).click();
  await expect(page.getByText("Toàn bộ dữ liệu đầu vào")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole("link", { name: "Xem kết quả và phần giải thích" }).click();
  await expect(page.getByRole("heading", { name: "Chi tiết lượt quét" })).toBeVisible();
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
  await page.getByRole("link", { name: "Tổng quan", exact: true }).click();
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(0);
});
