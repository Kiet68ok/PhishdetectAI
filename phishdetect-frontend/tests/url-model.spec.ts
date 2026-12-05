import { test, expect, type Page } from "@playwright/test";

// Synthetic API fixtures test presentation and permissions, not model accuracy.
const id = "33333333-3333-4333-8333-333333333333";
const analysis = {
  provider: "c3_url", scope: "url_channel", score_kind: "url_channel_score", model: "C3 URL channel / XGBoost",
  threshold: .5, calibrated: false, risk_score: .8372, is_phishing: true, url: "https://example.com/verify-account",
  features: { url_length: 34, has_https: 1, domain_entropy: 3.2614 },
  top_factors: [{ feature: "domain_entropy", shap_value: 1.2614 }, { feature: "has_https", shap_value: -.3241 }], base_value: -.82,
  note: "A URL-channel score at a local threshold; not a calibrated phishing probability or full email-cascade result.",
};
const result = { scan_id: id, scan_type: "url", result_label: "phishing", confidence_score: analysis.risk_score, risk_level: "high", detection_method: "ml", model_version: "c3-url:fixture", processing_time_ms: 19, created_at: "2026-10-09T10:30:00Z", shap_status: "completed", input_data: analysis.url, can_feedback: true, analysis };
async function setup(page: Page, signedIn = true, scanResult: Record<string, unknown> = result) {
  const analysisProvider = (scanResult.analysis as { provider?: unknown } | undefined)?.provider;
  const urlProvider = analysisProvider === "urlnet" ? "urlnet" : "c3_url";
  if (signedIn) await page.addInitScript(() => localStorage.setItem("phishdetect_refresh_token", "url-model-ui-fixture"));
  await page.route("**/health", r => r.fulfill({ json: { status: "ok" } }));
  await page.route("**/api/**", route => {
    const path = new URL(route.request().url()).pathname;
    if (!path.startsWith("/api/")) return route.continue();
    let json: unknown = {};
    if (path.endsWith("/refresh")) json = { access_token: "fixture-access" };
    else if (path.endsWith("/me")) json = { id: "fixture-user", username: "URL reviewer", email: "reviewer@example.com", role: "user", status: "active" };
    else if (path === "/api/url-engine") json = { provider: urlProvider, default_model: urlProvider === "urlnet" ? "E240" : "c3-url", status: "ready", message: "The configured URL model is connected." };
    else if (path === "/api/check-url" || path.startsWith("/api/scan/")) json = scanResult;
    else if (path.startsWith("/api/explain/")) json = { scan_id: id, status: "completed", explanation_data: { analysis, top_factors: analysis.top_factors, base_value: analysis.base_value } };
    else if (path === "/api/history") json = { items: [{ ...result, id, source: "web", input_preview: result.input_data }], total: 1, page: 1, page_size: 20 };
    return route.fulfill({ json });
  });
}

test("URL scans show only the XGBoost score and TreeSHAP evidence", async ({ page }) => {
  await setup(page);
  await page.goto("/url-scan");
  await page.getByRole("textbox", { name: "URL cần kiểm tra" }).fill(analysis.url);
  await page.getByRole("button", { name: "Phân tích URL", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Phát hiện dấu hiệu lừa đảo" })).toBeVisible();
  await expect(page.locator(".report-score-number")).toContainText("0.8372");
  await expect(page.locator(".result-panel")).not.toContainText("Nguồn tin đe dọa");
  await page.getByRole("tab", { name: "Bằng chứng" }).click();
  await expect(page.locator(".url-factors")).toBeVisible();
  await expect(page.locator(".url-factors")).toContainText("+1.2614");
});

test("manual URL scan preserves query, fragment, escaping and the API verdict", async ({ page }) => {
  const url = "https://EXAMPLE.test/%2fPath?mode=fixture&x=1#section";
  const score = .123456789;
  await setup(page);
  let payload: unknown;
  await page.route("**/api/check-url", route => {
    payload = route.request().postDataJSON();
    return route.fulfill({ json: { ...result, input_data: url, result_label: "safe",
      confidence_score: score, risk_level: "low", analysis: { ...analysis, url, risk_score: score, is_phishing: false } } });
  });
  await page.goto("/url-scan");
  await page.getByRole("textbox", { name: "URL cần kiểm tra" }).fill(url);
  await page.getByRole("button", { name: "Phân tích URL", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Không phát hiện mối đe dọa" })).toBeVisible();
  expect(payload).toEqual({ url });
  await expect(page.locator(".report-score-number strong")).toHaveText("0.1235");
  await expect(page.locator(".result-panel")).toContainText(url);
});

test("trained URL channel shows honest scores, threshold and signed model evidence", async ({ page }) => {
  await setup(page);
  const errors: string[] = []; page.on("pageerror", e => errors.push(e.message));
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/url-scan");
  await expect(page.getByText("Đã kết nối", { exact: true })).toBeVisible();
  await page.getByRole("textbox", { name: "URL cần kiểm tra" }).fill(analysis.url);
  await page.getByRole("button", { name: "Phân tích URL", exact: true }).click();
  await expect(page.locator(".c3-score")).toHaveText("ĐIỂM MÔ HÌNH0.8372Đầu ra kênh URL");
  await expect(page.getByRole("img", { name: "Điểm mô hình 0.8372, ngưỡng quyết định 0.5000" })).toBeVisible();
  await expect(page.getByText("Chưa hiệu chuẩn", { exact: true })).toBeVisible();
  await page.getByRole("tab", { name: "Bằng chứng" }).click();
  await expect(page.getByText("-0.3241", { exact: true })).toBeVisible();
  await expect(page.locator(".result-panel")).not.toContainText("Độ tin cậy");
  await expect(page.locator(".result-panel")).not.toContainText("Kết quả demo");
  await page.getByText("Đặc trưng được trích xuất", { exact: false }).click();
  await expect(page.getByRole("cell", { name: "domain_entropy" })).toBeVisible();
  await page.getByText("Đặc trưng được trích xuất", { exact: false }).click();
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
  await page.screenshot({ path: "test-results/url-model-desktop.png", fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
  await page.screenshot({ path: "test-results/url-model-mobile.png", fullPage: true });
  expect(errors).toEqual([]);
});

test("guests can inspect current URL TreeSHAP without gaining history access", async ({ page }) => {
  await setup(page, false);
  let explanationRequests = 0;
  await page.route("**/api/explain/*", route => { explanationRequests++; return route.fulfill({ status: 403, json: { detail: "Forbidden" } }); });
  await page.goto("/url-scan");
  await page.getByRole("textbox", { name: "URL cần kiểm tra" }).fill(analysis.url);
  await page.getByRole("button", { name: "Phân tích URL", exact: true }).click();
  await expect(page.locator(".c3-score")).toBeVisible();
  await expect(page.getByText("Đăng nhập rồi thực hiện lượt quét mới", { exact: false })).toBeVisible();
  await page.getByRole("tab", { name: "Bằng chứng" }).click();
  await expect(page.locator(".url-factors")).toBeVisible();
  await expect(page.locator(".url-factors")).toContainText("+1.2614");
  await expect(page.getByRole("button", { name: "In / Lưu PDF" })).toHaveCount(0);
  expect(explanationRequests).toBe(0);
});

test("model failure is explicit and a recovered service produces a fresh result", async ({ page }) => {
  await setup(page);
  let connected = false;
  await page.route("**/api/url-engine", r => r.fulfill({ json: { provider: "c3_url", status: connected ? "ready" : "unavailable", default_model: "c3-url", message: connected ? "Connected" : "URL model service is unavailable." } }));
  await page.route("**/api/check-url", r => connected ? r.fulfill({ json: result }) : r.fulfill({ status: 503, json: { detail: "URL model service is unavailable." } }));
  await page.goto("/url-scan");
  await expect(page.getByText("Chưa kết nối", { exact: true })).toBeVisible();
  await page.getByRole("textbox", { name: "URL cần kiểm tra" }).fill(analysis.url);
  await page.getByRole("button", { name: "Phân tích URL", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("URL model service is unavailable.");
  await expect(page.locator(".result-panel")).toHaveCount(0);
  connected = true;
  await page.getByRole("button", { name: "Làm mới kết nối mô hình URL" }).click();
  await expect(page.locator(".engine-state")).toHaveText("Đã kết nối");
  await page.getByRole("button", { name: "Phân tích URL", exact: true }).click();
  await page.getByRole("tab", { name: "Bằng chứng" }).click();
  await expect(page.locator(".url-factors")).toBeVisible();
});

test("saved URL evidence exports a focused print report with provenance", async ({ page }) => {
  await setup(page);
  await page.route("**/api/scan/*", r => r.fulfill({ json: { ...result, detection_method: "cache" } }));
  await page.goto(`/scan/${id}`);
  await page.getByRole("tab", { name: "Bằng chứng" }).click();
  await expect(page.getByText("Bằng chứng được lưu cùng kết quả trong bộ nhớ đệm.", { exact: false })).toBeVisible();
  await page.evaluate(() => { (window as any).__printed = false; window.print = () => { (window as any).__printed = true; }; });
  await page.getByRole("button", { name: "In / Lưu PDF" }).click();
  expect(await page.evaluate(() => (window as any).__printed)).toBe(true);
  await page.emulateMedia({ media: "print" });
  await expect(page.locator(".app-topbar")).toBeHidden();
  await expect(page.locator(".app-sidebar")).toBeHidden();
  await expect(page.getByRole("heading", { name: "PhishDetect · Báo cáo quét" })).toBeVisible();
  await expect(page.locator(".scan-report-heading")).toContainText(id);
  await expect(page.locator(".scan-report-content")).toContainText(analysis.url);
  await expect(page.locator(".url-factors")).toBeVisible();
  await page.pdf({ path: "test-results/url-model-report.pdf", format: "A4", printBackground: true });
  await page.screenshot({ path: "test-results/url-model-print.png", fullPage: true });
  await page.emulateMedia({ media: "screen" });
  await page.goto("/history");
  await expect(page.getByText("c3-url:fixture", { exact: true })).toBeVisible();
});

test("history date filters use local day boundaries and selected deletion uses owned IDs", async ({ page }) => {
  await setup(page);
  let params = new URLSearchParams();
  let removed: string[] = [];
  const row = { ...result, id, source: "web", input_preview: result.input_data };
  await page.route("**/api/history?*", route => {
    params = new URL(route.request().url()).searchParams;
    return route.fulfill({ json: { items: removed.length ? [] : [row], total: removed.length ? 0 : 1, page: 1, page_size: 20 } });
  });
  await page.route("**/api/history/bulk-delete", route => {
    removed = route.request().postDataJSON().scan_ids;
    return route.fulfill({ status: 204 });
  });
  await page.goto("/history");
  await expect(page.getByText("c3-url:fixture", { exact: true })).toBeVisible();
  await page.getByLabel("Từ ngày", { exact: true }).fill("2026-10-01");
  await page.getByLabel("Đến ngày", { exact: true }).fill("2026-10-09");
  await page.getByRole("button", { name: "Áp dụng ngày" }).click();
  await expect.poll(() => params.has("start_date") && params.has("end_date")).toBe(true);
  const expectedDates = await page.evaluate(() => [new Date("2026-10-01T00:00:00").toISOString(), new Date("2026-10-09T23:59:59.999").toISOString()]);
  expect([params.get("start_date"), params.get("end_date")]).toEqual(expectedDates);
  await page.getByLabel("Chọn tất cả lượt quét trên trang này").check();
  await expect(page.getByRole("button", { name: "Xóa mục đã chọn" })).toBeEnabled();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  page.once("dialog", dialog => dialog.accept());
  await page.getByRole("button", { name: "Xóa mục đã chọn" }).click();
  await expect(page.getByText("Không có lượt quét phù hợp", { exact: true })).toBeVisible();
  expect(removed).toEqual([id]);
});

test("URLNet presents its saved binary decision without invented TreeSHAP evidence", async ({ page }) => {
  const urlnetAnalysis = {
    provider: "urlnet", scope: "url_only", score_kind: "logit_margin", calibrated: false,
    fetches_url: false, model: "E240", model_revision: "portable-v2", inference_fingerprint: "a".repeat(64),
    url: "https://fixture.invalid/account-check", flagged: false, raw_margin: -2.9922924041748047,
    decision_threshold: 1.6048879623413086, risk_score: 0.04777529375093794, threshold: 1.6048879623413086,
    score_type: "logit1_minus_logit0_not_probability", limits: { char_cut: false, word_cut: false, subword_cut: false },
    scheme: "https", note: "Fixture only: URLNet analyses the submitted URL string and does not visit its destination.",
  };
  const urlnetResult = {
    ...result, input_data: urlnetAnalysis.url, result_label: "safe", risk_level: "low", confidence_score: urlnetAnalysis.risk_score,
    model_version: "urlnet:E240:portable-v2", analysis: urlnetAnalysis,
  };
  await setup(page, true, urlnetResult);
  await page.goto("/url-scan");
  await expect(page.getByText("Đã kết nối", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: /URLNet/ })).toBeVisible();
  await expect(page.getByText("Kênh URL C3", { exact: true })).toHaveCount(0);
  await page.getByRole("textbox", { name: "URL cần kiểm tra" }).fill(urlnetAnalysis.url);
  await page.getByRole("button", { name: "Phân tích URL", exact: true }).click();

  await expect(page.getByText("URLNET: CHƯA GẮN CỜ", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "URLNet chưa gắn cờ phishing" })).toBeVisible();
  const overview = page.locator(".result-tab-panel:not([hidden])");
  await expect(overview.getByText("URLNet đưa ra quyết định như thế nào?", { exact: true })).toBeVisible();
  await expect(overview.locator(".evidence-meter-caption")).toContainText("URLNet chưa gắn cờ phishing.");
  await expect(overview.locator(".evidence-partial-note")).toContainText("không phải xác suất phishing đã hiệu chuẩn");
  await expect(overview.locator(".evidence-disclosure")).toContainText("không có TreeSHAP");
  await expect(page.locator(".url-factors")).toHaveCount(0);
});
