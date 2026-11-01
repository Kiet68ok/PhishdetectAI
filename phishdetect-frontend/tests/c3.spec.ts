import { test, expect, type Page } from "@playwright/test";

// Synthetic contract responses, NOT measurements from the C3 model.
const id = "22222222-2222-4222-8222-222222222222";
const analysis = { provider: "c3", score_kind: "cascade_score", zone: 2, label: "Malicious", score: .97, p_stage1: .73, p_stage2: .97, decided_by: "stage two (full model)", flag_alpha_1pct: true, "flag_alpha_0.1pct": true, has_url: true, has_header: true, n_urls: 1, meta: { model: "c3-ft", ms_total: 32, ms_stage1: 8, n: 1, n_stage2: 1 } };
const result = { scan_id: id, scan_type: "email", result_label: "malicious", risk_level: "high", confidence_score: .97, detection_method: "ml", model_version: "c3:c3-ft:fixture", processing_time_ms: 42, created_at: "2026-10-08T10:00:00Z", can_feedback: true, shap_status: "completed", analysis };
const explanation = { scan_id: id, status: "completed", explanation_data: { top_factors: [], c3_explanation: { channels: { URL: .63, Header: -.3, Text: .5, BodyStructure: .12 }, text_terms: [{ term: "verify account", weight: .23 }, { term: "<img src=x onerror=alert(1)>", weight: -.04 }], urls: ["http://example.com/verify"], url_factors: [{ feature: "url_length", contrib: .17 }] } } };
const info = { models: { "c3-ft": { label: "C3-FT-Casc (fine-tuned DistilBERT)", thresholds: { p1: { "0.01": .93 } }, tau: { "0.01": [.01, .96] }, recalibrated: null }, c3: { label: "C3-Casc (frozen DistilBERT)", thresholds: {}, tau: {}, recalibrated: null } }, versions: { python: "fixture" }, policy: "Research verification" };

async function setup(page: Page, role = "user") {
  await page.addInitScript(() => localStorage.setItem("phishdetect_refresh_token", "c3-ui-fixture"));
  await page.route("**/health", r => r.fulfill({ json: { status: "ok" } }));
  await page.route("**/api/**", route => {
    const p = new URL(route.request().url()).pathname;
    if (!p.startsWith("/api/")) return route.continue();
    let json: unknown = {};
    if (p.endsWith("/refresh")) json = { access_token: "fixture-access" };
    else if (p.endsWith("/me")) json = { id: "fixture-user", username: "Research reviewer", email: "reviewer@example.com", role, status: "active" };
    else if (p === "/api/email-engine") json = { provider: "c3", status: "ready", default_model: "c3-ft", message: "C3-Phish is connected." };
    else if (p.startsWith("/api/check-email") || p.startsWith("/api/scan/")) json = result;
    else if (p.startsWith("/api/explain/")) json = explanation;
    else if (p === "/api/admin/c3/info") json = info;
    return route.fulfill({ json });
  });
}

test("email service state is explicit, recoverable and never fabricates a prediction", async ({ page }) => {
  await setup(page);
  let connected = false;
  await page.route("**/api/email-engine", r => r.fulfill({ json: { provider: "c3", default_model: "c3-ft", status: connected ? "ready" : "not_configured", message: connected ? "Connected" : "C3-Phish has not been connected yet." } }));
  await page.goto("/email-scan");
  await expect(page.getByRole("button", { name: "Phân tích email" })).toBeDisabled();
  await expect(page.getByText("Chưa kết nối", { exact: true })).toBeVisible();
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
  await page.screenshot({ path: "test-results/c3-not-connected.png", fullPage: true });
  connected = true;
  await page.getByRole("button", { name: "Làm mới kết nối mô hình" }).click();
  await expect(page.getByRole("button", { name: "Phân tích email" })).toBeEnabled();
  await page.getByRole("button", { name: /Ví dụ email hóa đơn/ }).click();
  await page.route("**/api/check-email", r => r.fulfill({ status: 503, json: { detail: "C3-Phish rejected the service credentials. Please contact the administrator." } }));
  await page.getByRole("button", { name: "Phân tích email" }).click();
  await expect(page.getByRole("alert")).toContainText("service credentials");
  await expect(page.locator(".result-panel")).toHaveCount(0);
  expect(await page.evaluate(() => localStorage.getItem("phishdetect_refresh_token"))).toBe("c3-ui-fixture");
});

test("compose, raw email and binary EML submissions display stage scores and signed signals", async ({ page }) => {
  await setup(page);
  await page.setViewportSize({ width: 1440, height: 1000 });
  const errors: string[] = []; page.on("pageerror", e => errors.push(e.message));
  let payload: any;
  await page.route("**/api/check-email", r => { payload = r.request().postDataJSON(); return r.fulfill({ json: { ...result, model_version: `c3:${payload.model}:fixture`, analysis: { ...analysis, has_header: Boolean(payload.raw), meta: { ...analysis.meta, model: payload.model } } } }); });
  await page.goto("/email-scan");
  await page.getByRole("button", { name: /Đánh cắp thông tin đăng nhập/ }).click();
  const subject = await page.getByLabel("Tiêu đề email", { exact: true }).inputValue();
  const body = await page.getByLabel("Nội dung email", { exact: true }).inputValue();
  await page.getByLabel("Mô hình phân tích").selectOption("c3");
  await page.getByRole("button", { name: "Phân tích email" }).click();
  await expect(page.getByText("ĐỘC HẠI", { exact: true })).toBeVisible();
  expect(payload.model).toBe("c3"); expect(payload.sender).toBe("security@example.com");
  expect(payload.subject).toBe(subject); expect(payload.body).toBe(body);
  expect(payload.raw).toBeUndefined();
  await expect(page.getByText("Chưa cung cấp header email gốc", { exact: true })).toBeVisible();
  await expect(page.locator(".c3-score")).toContainText("0.9700");
  await page.getByRole("tab", { name: "Bằng chứng" }).click();
  await expect(page.getByText("Những yếu tố ảnh hưởng đến kết quả")).toBeVisible();
  await expect(page.getByText("-0.300", { exact: true })).toBeVisible();
  await expect(page.locator(".c3-factors img")).toHaveCount(0);
  await expect(page.getByText("Kết quả demo", { exact: false })).toHaveCount(0);
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
  await page.screenshot({ path: "test-results/c3-email-desktop.png", fullPage: true });
  await page.getByRole("button", { name: "Email gốc", exact: true }).click();
  const raw = "From: test@example.com\nSubject: Raw\n\nHello world";
  await page.getByLabel("Email gốc / RFC 822").fill(raw);
  await page.getByRole("button", { name: "Phân tích email" }).click();
  await expect.poll(() => payload.raw).toBe(raw);
  await expect(page.getByText("Có header email gốc", { exact: true })).toBeVisible();
  // The existing API also includes compose fields; RAW takes precedence upstream.
  expect(payload.body).toBe(body); expect(payload.subject).toBe(subject);
  await page.getByRole("button", { name: "Tải tệp .eml", exact: true }).click();
  let multipart = "";
  await page.route("**/api/check-email-eml", r => { multipart = r.request().postDataBuffer()!.toString("latin1"); return r.fulfill({ json: result }); });
  await page.getByLabel("Tệp email", { exact: true }).setInputFiles({ name: "message.eml", mimeType: "message/rfc822", buffer: Buffer.from("From: test@example.com\r\n\r\nHello") });
  await page.getByRole("button", { name: "Phân tích email" }).click();
  await expect(page.locator(".result-panel")).toBeVisible(); expect(multipart).toContain("message.eml"); expect(multipart).toContain('name="model"');
  expect(multipart).toContain("From: test@example.com\r\n\r\nHello");
  await expect(page.getByText("Có header email gốc", { exact: true })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
  await page.screenshot({ path: "test-results/c3-email-mobile.png", fullPage: true });
  expect(errors).toEqual([]);
});

test("invoice example does not promise a safe label and missing headers stay visible", async ({ page }) => {
  await setup(page);
  await page.route("**/api/check-email", r => r.fulfill({json: {...result, analysis: {...analysis, has_header: false}}}));
  await page.goto("/email-scan");
  await expect(page.getByRole("button", {name: /Email bình thường/})).toHaveCount(0);
  await page.getByRole("button", {name: /Ví dụ email hóa đơn/}).click();
  await expect(page.getByLabel("Tiêu đề email", {exact: true})).toHaveValue("Your Google Cloud invoice is ready");
  await page.getByRole("button", {name: "Phân tích email", exact: true}).click();
  await expect(page.getByText("ĐỘC HẠI", {exact: true})).toBeVisible();
  await expect(page.locator(".c3-decision")).toContainText("Thiếu header/MIME gốc");
  await expect(page.locator(".c3-decision")).toContainText("Ưu tiên tải tệp .eml");
  await expect(page.getByText("Chưa cung cấp header email gốc", { exact: true })).toBeVisible();
  await expect(page.locator(".c3-score")).toContainText("0.9700");
});

test("history preserves early exit and feedback works for a C3 record", async ({ page }) => {
  await setup(page);
  await page.route("**/api/scan/*", r => r.fulfill({ json: { ...result, result_label: "safe", risk_level: "low", confidence_score: .03, analysis: { ...analysis, zone: 0, p_stage2: null, flag_alpha_1pct: false, "flag_alpha_0.1pct": false, decided_by: "stage one (early exit)" } } }));
  await page.goto(`/scan/${id}`);
  await expect(page.getByText("Đã bỏ qua", { exact: true })).toBeVisible();
  await expect(page.getByText("Không có cờ độc hại tại ngưỡng vận hành này")).toBeVisible();
  await page.getByRole("button", { name: "Báo cáo bỏ sót mối đe dọa" }).click();
  await expect(page.getByText("Đã ghi nhận phản hồi.", { exact: false })).toBeVisible();
});

test("admin research lab evaluates CSV, downloads predictions and shows strict reproduction metric", async ({ page }) => {
  await setup(page, "admin");
  await page.route("**/api/admin/c3/published-results", r => r.fulfill({ status: 503, json: { detail: "Research fixture is unavailable." } }));
  const metric = { recall: .8, fpr: .05, mcc: .7, fp: 1, fn: 2 };
  await page.route("**/api/admin/c3/evaluate", r => r.fulfill({ json: { meta: { n: 2, n_stage2: 1, ms_per_email: 12.7 }, zone_counts: { Malicious: 1, Legitimate: 1 }, metrics: { "alpha=1%": metric, "alpha=0.1%": { ...metric, recall: null, mcc: null } }, n_labeled: 2, predictions_csv: "zone,score\nLegitimate,0.1\nMalicious,0.9" } }));
  const stat = { mean: .9, sd: .01, reported: .9, match: true };
  await page.route("**/api/admin/c3/reproduce?*", r => r.fulfill({ json: { task: "main", n_seeds: 5, files: [{ name: "main_seed0_test_predictions.parquet", sha256: "abcd".repeat(16) }], rows: [{ model: "C3-FT-Casc", seeds: 5, mcc: stat, "recall@1%": stat, "fpr@1%": { ...stat, mean: .0105 }, "recall@0.1%": { ...stat, mean: .949 }, all_match: true }] } }));
  await page.goto("/admin?tab=models");
  await expect(page.getByText("C3-FT-Casc (fine-tuned DistilBERT)")).toBeVisible();
  await page.getByLabel("Tệp CSV đánh giá", { exact: true }).setInputFiles({ name: "set.csv", mimeType: "text/csv", buffer: Buffer.from("body,label\nhello,0\nverify,1") });
  await page.getByRole("button", { name: "Đánh giá CSV" }).click();
  await expect(page.getByText("80.00%", { exact: true })).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Tải CSV dự đoán" }).click();
  expect((await download).suggestedFilename()).toContain("predictions.csv");
  await page.getByRole("button", { name: "Tái tạo bảng" }).click();
  await expect(page.getByText("0.9490", { exact: false })).toBeVisible();
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
  await page.screenshot({ path: "test-results/c3-model-lab.png", fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});
