import { test, expect, type Page } from "@playwright/test";

async function adminSession(page: Page) {
  await page.addInitScript(() => localStorage.setItem("phishdetect_refresh_token", "review-fixture"));
  await page.route("**/health", r => r.fulfill({ json: { status: "ok" } }));
  await page.route("**/api/auth/refresh", r => r.fulfill({ json: { access_token: "review-token" } }));
  await page.route("**/api/auth/me", r => r.fulfill({ json: { id: "11111111-1111-4111-8111-111111111111", username: "Reviewer", email: "reviewer@example.com", role: "admin", status: "active" } }));
}

test("admin charts use all 24-hour results and global filters reach the API", async ({ page }) => {
  await adminSession(page);
  await page.route("**/api/admin/stats", r => r.fulfill({ json: { scans_last_24h: 250, phishing_detected_rate_pct: 10, harmful_detected_rate_pct: 30, cache_hit_ratio_pct: 12, mean_processing_time_ms: 45, pending_feedback_count: 2, verdict_counts: { safe: 175, phishing: 25, malicious: 50 }, method_counts: { ml: 200, cache: 30, threat_feed: 20 } } }));
  let params = new URLSearchParams();
  await page.route("**/api/admin/scan-history?*", r => {
    params = new URL(r.request().url()).searchParams;
    return r.fulfill({ json: { items: [], total: 0, page: 1, page_size: 20 } });
  });
  await page.goto("/admin");
  await expect(page.getByText("Tất cả 250 lượt quét trong 24 giờ qua", { exact: true })).toBeVisible();
  await expect(page.getByText("Độc hại (50)", { exact: true })).toBeVisible();
  await expect(page.getByText("30%", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Lịch sử quét toàn hệ thống", exact: true }).click();
  await page.getByLabel("Tìm trong lịch sử toàn hệ thống").fill("verification");
  await page.getByLabel("Nguồn lượt quét").selectOption("extension");
  await page.getByLabel("Từ ngày toàn hệ thống").fill("2026-10-01");
  await page.getByLabel("Đến ngày toàn hệ thống").fill("2026-10-10");
  await page.getByRole("button", { name: "Áp dụng bộ lọc" }).click();
  await expect.poll(() => params.get("keyword")).toBe("verification");
  expect(params.get("source")).toBe("extension");
  expect(params.has("start_date") && params.has("end_date")).toBe(true);
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: "test-results/review-admin-filters-mobile.png", fullPage: true });
});

test("original research stays visible without the model service and can be downloaded", async ({ page }) => {
  await adminSession(page);
  const errors: string[] = [];
  page.on("pageerror", e => errors.push(e.message));
  const table = { source: "original-table.csv", columns: ["model", "mcc"], rows: [{ model: "C3-Casc", mcc: "0.9800 ± 0.0010" }] };
  const ids = ["main", "verified", "latency", "deployment", "report", "roc", "validity", "cascade"];
  const files = Object.fromEntries(ids.map(id => [id, { filename: `${id}.csv`, sha256: "a".repeat(64), bytes: 20, download_url: `/api/admin/c3/published-files/${id}`, archive_member: `results/${id}` }]));
  await page.route("**/api/admin/c3/info", r => r.fulfill({ status: 503, json: { detail: "Model unavailable during fixture" } }));
  await page.route("**/api/admin/c3/published-results", r => r.fulfill({ json: { provenance: "Original supplied ATTT artifacts", scope: "Email research only", rerun_on_this_machine: false, tables: { main: table, verified: table, latency: table }, deployment: { n: 9618, full_records: {}, subject_body_only: {} }, files } }));
  await page.route("**/api/admin/c3/published-files/*", r => {
    const id = r.request().url().split("/").at(-1);
    return ["roc", "validity", "cascade"].includes(id!)
      ? r.fulfill({ contentType: "image/svg+xml", body: '<svg xmlns="http://www.w3.org/2000/svg" width="300" height="150"><text y="30">Original figure fixture</text></svg>' })
      : r.fulfill({ contentType: "text/csv", body: "model,mcc\nC3-Casc,0.98" });
  });
  await page.goto("/admin?tab=models");
  await expect(page.getByRole("heading", { name: "Kết quả thí nghiệm được cung cấp" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "C3-Casc", exact: true })).toBeVisible();
  await expect(page.getByRole("img", { name: /Hình được cung cấp từ ATTT/ })).toBeVisible();
  await page.getByLabel("Nhiệm vụ nghiên cứu đã công bố").selectOption("verified");
  const downloaded = page.waitForEvent("download");
  await page.getByRole("button", { name: "CSV kết quả gốc" }).click();
  expect((await downloaded).suggestedFilename()).toBe("verified.csv");
  await expect(page.getByRole("button", { name: "Đánh giá CSV", exact: true })).toBeDisabled();
  expect(errors).toEqual([]);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.screenshot({ path: "test-results/review-published-research.png", fullPage: true });
});
