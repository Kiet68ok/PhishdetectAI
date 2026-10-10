import { test, expect } from "@playwright/test";

// Synthetic API contracts; these checks do not measure model accuracy.
const shared = {
  scan_id: "33333333-3333-4333-8333-333333333333",
  scan_type: "url", result_label: "safe", confidence_score: 0.4999999994,
  risk_level: "low", detection_method: "ml", model_version: "c3-url:fixture",
  processing_time_ms: 17, created_at: "2026-10-13T00:00:00Z",
  analysis: { provider: "c3_url", threshold: 0.5, calibrated: false, score_kind: "url_channel_score" },
};

test("a shared result survives development effect replay and removes its token from the address", async ({ page }) => {
  const sent: string[] = [];
  await page.route("**/api/guest-scan/view", route => {
    sent.push(route.request().postDataJSON().token);
    return route.fulfill({ json: shared });
  });
  await page.goto("/shared-scan#temporary-test-token");
  await expect(page.getByRole("region", { name: "Kết quả quét chia sẻ" })).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
  await expect(page).toHaveURL(/\/shared-scan$/);
  expect(sent.length).toBeGreaterThan(0);
  expect(sent.every(token => token === "temporary-test-token")).toBe(true);
  expect(await page.evaluate(() => Object.values(localStorage).some(value => String(value).includes("temporary-test-token")))).toBe(false);
});

test("shared URL scores near the threshold retain enough precision to explain the saved verdict", async ({ page }) => {
  await page.route("**/api/guest-scan/view", route => route.fulfill({ json: shared }));
  await page.goto("/shared-scan#near-threshold-token");
  const result = page.getByRole("region", { name: "Kết quả quét chia sẻ" });
  await expect(result.getByText("Không phát hiện mối đe dọa", { exact: true })).toBeVisible();
  await expect(result.getByTitle("0.4999999994", { exact: true })).toHaveText("0.499999999");
  await expect(result.getByText("Ngưỡng quyết định URL", { exact: true })).toBeVisible();
});

test("expired and missing shared links show an error without a result", async ({ page }) => {
  let requests = 0;
  await page.route("**/api/guest-scan/view", route => {
    requests++;
    return route.fulfill({ status: 404, json: { detail: "This shared scan link is invalid or expired." } });
  });
  await page.goto("/shared-scan");
  await expect(page.getByRole("alert")).toContainText("không hợp lệ");
  expect(requests).toBe(0);
  await page.goto("/shared-scan#expired-test-token");
  await expect(page.getByRole("alert")).toContainText("invalid or expired");
  await expect(page.getByRole("region", { name: "Kết quả quét chia sẻ" })).toHaveCount(0);
});

test("opening another shared link in the same tab clears the previous verdict while loading", async ({ page }) => {
  let release!: () => void;
  const gate = new Promise<void>(resolve => { release = resolve; });
  let nextRequested = false;
  await page.route("**/api/guest-scan/view", async route => {
    if (route.request().postDataJSON().token === "first-token") return route.fulfill({ json: shared });
    nextRequested = true;
    await gate;
    return route.fulfill({ status: 404, json: { detail: "The second link has expired." } });
  });
  await page.goto("/shared-scan#first-token");
  await expect(page.getByRole("region", { name: "Kết quả quét chia sẻ" })).toBeVisible();
  await page.evaluate(() => { window.location.hash = "second-token"; });
  try {
    await expect.poll(() => nextRequested).toBe(true);
    await expect(page.getByRole("region", { name: "Kết quả quét chia sẻ" })).toHaveCount(0);
    await expect(page.getByText("Đang tải kết quả...", { exact: true })).toBeVisible();
    release();
    await expect(page.getByRole("alert")).toContainText("second link has expired");
    await expect(page.getByRole("region", { name: "Kết quả quét chia sẻ" })).toHaveCount(0);
  } finally { release(); }
});
