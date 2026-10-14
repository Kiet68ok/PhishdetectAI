import { test, expect, type Page } from "@playwright/test";

// Synthetic presentation fixtures; these do not assert model accuracy.
const id = "44444444-4444-4444-8444-444444444444";
const analysis = {
  provider: "c3_url", scope: "url_channel", score_kind: "url_channel_score", model: "C3 URL channel / XGBoost",
  threshold: .5, calibrated: false, risk_score: .8372, is_phishing: true, url: "https://example.com/verification",
  features: { u_len_max: 32, u_any_is_https: 1 }, top_factors: [{ feature: "u_len_max", shap_value: 1.2 }, { feature: "u_any_is_https", shap_value: -.3 }], base_value: -.8,
};
const base = {
  scan_id: id, scan_type: "url", result_label: "phishing", confidence_score: .8372, risk_level: "high", detection_method: "ml",
  model_version: "c3-url:fixture", processing_time_ms: 24, created_at: "2026-10-10T09:00:00Z", shap_status: "completed",
  input_data: analysis.url, can_feedback: true, analysis,
};
async function setup(page: Page, result: object = base) {
  await page.addInitScript(() => localStorage.setItem("phishdetect_refresh_token", "report-fixture"));
  await page.route("**/health", r => r.fulfill({ json: { status: "ok" } }));
  await page.route("**/api/**", route => {
    const path = new URL(route.request().url()).pathname;
    if (!path.startsWith("/api/")) return route.continue();
    let json: unknown = {};
    if (path.endsWith("/refresh")) json = { access_token: "fixture-token" };
    else if (path.endsWith("/me")) json = { id: "reviewer", username: "Reviewer", email: "reviewer@example.com", role: "admin", status: "active" };
    else if (path === "/api/url-engine") json = { provider: "c3_url", status: "ready", default_model: "c3-url", message: "URL channel connected." };
    else if (path === "/api/check-url" || path.startsWith("/api/scan/")) json = result;
    else if (path.startsWith("/api/explain/")) json = { status: "completed", explanation_data: { analysis, top_factors: analysis.top_factors } };
    return route.fulfill({ json });
  });
}

test("report tabs support keyboard, PDF includes inactive panels, and new scan focuses input", async ({ page }) => {
  await setup(page);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/url-scan");
  await page.getByRole("textbox", { name: "URL cần kiểm tra" }).fill(analysis.url);
  await page.getByRole("button", { name: "Phân tích URL", exact: true }).click();
  const overview = page.getByRole("tab", { name: "Tổng quan", exact: true });
  await expect(overview).toHaveAttribute("aria-selected", "true");
  await overview.focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("tab", { name: "Bằng chứng" })).toBeFocused();
  await expect(page.locator(".url-factors")).toBeVisible();
  await page.keyboard.press("End");
  await expect(page.getByRole("tab", { name: "Nội dung đã gửi" })).toBeFocused();
  await expect(page.locator(".scan-report-content pre")).toHaveText(analysis.url);
  await page.keyboard.press("Home");
  await expect(overview).toBeFocused();
  await expect(page.locator(".scan-report-content")).toBeHidden();
  await page.evaluate(() => window.dispatchEvent(new Event("beforeprint")));
  await page.emulateMedia({ media: "print" });
  await expect(page.locator("html")).toHaveCSS("color-scheme", "light");
  await expect(page.locator(".url-factors")).toBeVisible();
  await expect(page.locator(".scan-report-content pre")).toBeVisible();
  await expect(page.locator(".report-tabs")).toBeHidden();
  await expect(page.locator(".scan-input")).toBeHidden();
  await expect(page.locator(".evidence-method-details")).toHaveAttribute("open", "");
  await expect(page.getByText("TreeSHAP giải thích kênh URL XGBoost này.", { exact: false })).toBeVisible();
  await page.evaluate(() => window.dispatchEvent(new Event("afterprint")));
  await page.emulateMedia({ media: "screen" });
  await expect(page.locator(".evidence-method-details")).not.toHaveAttribute("open", "");
  await page.getByRole("button", { name: "Quét mới", exact: true }).click();
  await expect(page.getByRole("textbox", { name: "URL cần kiểm tra" })).toBeFocused();
  await expect(page.getByRole("textbox", { name: "URL cần kiểm tra" })).toBeInViewport();
});

test("long URLs stay readable in the report on desktop, tablet and narrow mobile", async ({ page }) => {
  const longURL = `https://example.com/${"verify-account-".repeat(65)}?redirect=%3Cscript%3E`;
  await setup(page, { ...base, input_data: longURL, analysis: { ...analysis, url: longURL } });
  await page.goto(`/scan/${id}`);
  for (const width of [1440, 768, 390, 360]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.getByRole("tab", { name: "Tổng quan", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Phát hiện dấu hiệu lừa đảo" })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.locator(".scan-report").screenshot({ path: `test-results/report-overview-${width}.png` });
    await page.getByRole("tab", { name: "Bằng chứng" }).click();
    await expect(page.locator(".url-factors")).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    if (width === 1440 || width === 390) await page.locator(".scan-report").screenshot({ path: `test-results/report-evidence-${width}.png` });
    await page.getByRole("tab", { name: "Nội dung đã gửi" }).click();
    await expect(page.locator(".scan-report-content pre")).toHaveText(longURL);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  }
});

test("a score just below the threshold remains distinguishable after rounding", async ({ page }) => {
  const score = .499999999;
  await setup(page, { ...base, result_label: "safe", risk_level: "low", confidence_score: score, analysis: { ...analysis, risk_score: score, is_phishing: false } });
  await page.goto(`/scan/${id}`);
  await expect(page.getByRole("heading", { name: "Không phát hiện mối đe dọa" })).toBeVisible();
  await expect(page.locator(".report-score-number")).toContainText("≈ 0.5000");
  await expect(page.locator(".url-operating-point")).toContainText("0.499999999");
  await expect(page.getByText("Điểm số gần ngưỡng.", { exact: false })).toBeVisible();
  await page.setViewportSize({ width: 360, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("legacy non-model scan records are identified without threat-feed UI", async ({ page }) => {
  await setup(page, { ...base, detection_method: "threat_feed", model_version: null, analysis: null, confidence_score: 1 });
  await page.goto(`/scan/${id}`);
  await expect(page.locator(".report-metadata")).toContainText("Bản ghi quét cũ");
  await expect(page.locator(".report-score")).toBeVisible();
  await expect(page.locator(".scan-report")).not.toContainText("Threat-feed match");
  await expect(page.locator(".scan-report")).not.toContainText("No model was run");
});

test("unavailable evidence can recover without losing the verdict", async ({ page }) => {
  await setup(page);
  let available = false;
  await page.route("**/api/explain/*", route => route.fulfill({ json: { status: "completed", explanation_data: available ? { analysis, top_factors: analysis.top_factors } : null } }));
  await page.goto(`/scan/${id}`);
  await page.getByRole("tab", { name: "Bằng chứng" }).click();
  await expect(page.getByRole("heading", { name: "Chưa có phần giải thích" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Phát hiện dấu hiệu lừa đảo" })).toBeVisible();
  available = true;
  await page.getByRole("button", { name: "Thử lại", exact: true }).click();
  await expect(page.locator(".url-factors")).toBeVisible();
});

test("admins can save and clear a resolution note without changing feedback status", async ({ page }) => {
  await setup(page);
  let item = { id: "feedback-review", scan_id: id, status: "reviewed", feedback_type: "false_positive", comment: "Please review", resolution_note: "Original note", created_at: base.created_at };
  const updates: object[] = [];
  await page.route("**/api/feedback/admin*", route => route.fulfill({ json: [item] }));
  await page.route("**/api/feedback/admin/*", route => {
    const data = route.request().postDataJSON(); updates.push(data);
    item = { ...item, ...data, resolution_note: data.resolution_note || null };
    return route.fulfill({ json: item });
  });
  await page.goto("/admin?tab=feedback");
  await expect(page.getByLabel("Ghi chú xử lý")).toHaveValue("Original note");
  await expect(page.getByRole("button", { name: "Lưu ghi chú", exact: true })).toBeDisabled();
  await page.getByLabel("Ghi chú xử lý").fill("Updated note");
  await page.getByRole("button", { name: "Lưu ghi chú", exact: true }).click();
  await expect(page.getByRole("button", { name: "Lưu ghi chú", exact: true })).toBeDisabled();
  expect(updates[0]).toEqual({ status: "reviewed", resolution_note: "Updated note" });
  await page.getByLabel("Ghi chú xử lý").fill("");
  await page.getByRole("button", { name: "Lưu ghi chú", exact: true }).click();
  await expect(page.getByRole("button", { name: "Lưu ghi chú", exact: true })).toBeDisabled();
  expect(updates[1]).toEqual({ status: "reviewed", resolution_note: "" });
  await page.reload();
  await expect(page.getByLabel("Ghi chú xử lý")).toHaveValue("");
});
