import { test, expect, type Page, type Route } from "@playwright/test";

const scanId = "11111111-1111-4111-8111-111111111111";
const record = {
  scan_id: scanId, scan_type: "email", result_label: "malicious", confidence_score: 0.86,
  risk_level: "high", detection_method: "ml", model_version: "mock-heuristic-v0.1-email",
  processing_time_ms: 12, created_at: "2026-10-10T10:30:00Z", shap_status: "completed", can_feedback: true,
  input_data: "Invoice review", source: "web",
};
const row = (preview: string) => ({ ...record, id: scanId, input_preview: preview });

async function session(page: Page, signedIn = true) {
  if (signedIn) await page.addInitScript(() => localStorage.setItem("phishdetect_refresh_token", "frontend-audit"));
  await page.route("**/health", route => route.fulfill({ json: { status: "ok" } }));
  await page.route("**/api/auth/google/status", route => route.fulfill({ json: { enabled: false } }));
  await page.route("**/api/auth/google/linked", route => route.fulfill({ json: {
    enabled: false, linked: false, has_password: true,
  } }));
  await page.route("**/api/auth/refresh", route => route.fulfill({ json: { access_token: "frontend-audit-access" } }));
  await page.route("**/api/auth/me", route => route.fulfill({ json: {
    id: "user-1", username: "Reviewer", email: `${"long.email".repeat(8)}@example.com`,
    role: "user", status: "active", created_at: record.created_at,
  } }));
  await page.route("**/api/scan/*", route => route.fulfill({ json: record }));
  await page.route("**/api/explain/*", route => route.fulfill({ json: {
    scan_id: scanId, status: "completed", explainer_type: "TreeExplainer(mock)",
    explanation_data: { base_value: 0, top_factors: [] },
  } }));
}

test("history keeps applied filters and page after pagination, detail, back and reload", async ({ page }) => {
  await session(page);
  const requests: URLSearchParams[] = [];
  await page.route("**/api/history?*", route => {
    const params = new URL(route.request().url()).searchParams;
    requests.push(params);
    const pageNumber = Number(params.get("page") ?? 1);
    return route.fulfill({ json: { items: [row(`Invoice page ${pageNumber}`)], page: pageNumber, total: 45, page_size: 20 } });
  });
  await page.goto("/history?q=invoice&type=email&verdict=malicious&from=2026-10-01&to=2026-10-10&page=2");
  await expect(page.getByText("Invoice page 2", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Tìm trong lịch sử quét")).toHaveValue("invoice");
  await expect(page.getByLabel("Loại lượt quét")).toHaveValue("email");
  await expect(page.getByLabel("Kết luận quét")).toHaveValue("malicious");
  await expect(page.getByLabel("Từ ngày", { exact: true })).toHaveValue("2026-10-01");
  expect(requests.at(-1)?.has("start_date")).toBe(true);

  await page.getByLabel("Tìm trong lịch sử quét").fill("not applied");
  await page.getByRole("button", { name: "Trang sau", exact: true }).click();
  await expect(page.getByText("Invoice page 3", { exact: true })).toBeVisible();
  expect(requests.at(-1)?.get("keyword")).toBe("invoice");
  await expect(page).toHaveURL(/page=3/);
  await page.getByRole("link", { name: /Invoice page 3/ }).click();
  await expect(page.getByRole("heading", { name: "Chi tiết lượt quét" })).toBeVisible();
  await page.getByRole("link", { name: "Quay lại lịch sử quét" }).click();
  await expect(page).toHaveURL(/page=3/);
  await expect(page.getByLabel("Tìm trong lịch sử quét")).toHaveValue("invoice");
  await page.reload();
  await expect(page.getByText("Invoice page 3", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Xóa bộ lọc", exact: true }).click();
  await expect(page).toHaveURL(/\/history$/);
  await expect(page.getByLabel("Từ ngày", { exact: true })).toHaveValue("");
  await expect(page.getByText("Invoice page 1", { exact: true })).toBeVisible();
});

test("a slow history request cannot overwrite a newer filter result", async ({ page }) => {
  await session(page);
  let slowRequest: Route | undefined;
  await page.route("**/api/history?*", route => {
    const params = new URL(route.request().url()).searchParams;
    if (params.get("keyword") === "alpha" && !params.has("scan_type")) { slowRequest = route; return; }
    return route.fulfill({ json: { items: [row(params.get("scan_type") === "url" ? "Latest URL result" : "Initial result")], page: 1, total: 1, page_size: 20 } });
  });
  await page.goto("/history");
  await expect(page.getByText("Initial result", { exact: true })).toBeVisible();
  await page.getByLabel("Tìm trong lịch sử quét").fill("alpha");
  await page.getByRole("button", { name: "Tìm kiếm", exact: true }).click();
  await expect.poll(() => !!slowRequest).toBe(true);
  await page.getByLabel("Loại lượt quét").selectOption("url");
  await expect(page.getByText("Latest URL result", { exact: true })).toBeVisible();
  await slowRequest!.fulfill({ json: { items: [row("Outdated result")], page: 1, total: 1, page_size: 20 } });
  await expect(page.getByText("Latest URL result", { exact: true })).toBeVisible();
  await expect(page.getByText("Outdated result", { exact: true })).toHaveCount(0);
});

test("deleting the last row on a page returns to an existing page", async ({ page }) => {
  await session(page);
  let deleted = false;
  await page.route("**/api/history?*", route => {
    const pageNumber = Number(new URL(route.request().url()).searchParams.get("page"));
    return route.fulfill({ json: {
      items: deleted && pageNumber > 1 ? [] : [row(pageNumber > 1 ? "Last scan on page" : "Remaining scans")],
      page: pageNumber, total: deleted ? 20 : 21, page_size: 20,
    } });
  });
  await page.route(`**/api/history/${scanId}`, route => { deleted = true; return route.fulfill({ status: 204 }); });
  page.on("dialog", dialog => dialog.accept());
  await page.goto("/history?page=2");
  await expect(page.getByText("Last scan on page", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Xóa lượt quét", exact: true }).click();
  await expect(page.getByText("Remaining scans", { exact: true })).toBeVisible();
  await expect(page).toHaveURL(/\/history$/);
  await expect(page.getByRole("button", { name: "Trang sau", exact: true })).toBeDisabled();
});

test("registration validates blank names and multibyte password length before submitting", async ({ page }) => {
  await session(page, false);
  let submissions = 0;
  await page.route("**/api/auth/register", route => { submissions++; return route.fulfill({ status: 201, json: {
    id: "register-fixture", email: "reviewer@example.com", username: "Reviewer", role: "user", status: "pending",
    has_password: true, created_at: record.created_at, delivery_status: "sent", resend_after_seconds: 60,
  } }); });
  await page.goto("/register");
  await page.getByLabel("Email", { exact: true }).fill("reviewer@example.com");
  await page.getByLabel("Tên người dùng", { exact: true }).fill("   ");
  await page.getByLabel("Mật khẩu", { exact: true }).fill("Password1!");
  await page.getByLabel("Xác nhận mật khẩu", { exact: true }).fill("Password1!");
  await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("Tên người dùng không được để trống");
  await page.getByLabel("Tên người dùng", { exact: true }).fill("Reviewer");
  const longPassword = `Ab1!${"ộ".repeat(24)}`;
  await page.getByLabel("Mật khẩu", { exact: true }).fill(longPassword);
  await page.getByLabel("Xác nhận mật khẩu", { exact: true }).fill(longPassword);
  await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("Tối đa 72 byte UTF-8");
  expect(submissions).toBe(0);
  await page.getByLabel("Mật khẩu", { exact: true }).fill("Password1!");
  await page.getByLabel("Xác nhận mật khẩu", { exact: true }).fill("Password1!");
  await page.getByRole("button", { name: "Tạo tài khoản", exact: true }).click();
  await expect(page).toHaveURL(/\/verification-pending$/);
  await expect(page.getByRole("heading", { name: "Kiểm tra email của bạn" })).toBeVisible();
  await expect(page.getByText("Kích hoạt tài khoản demo")).toHaveCount(0);
  expect(submissions).toBe(1);
});

test("long profile fields fit mobile and password errors are accessible", async ({ page }) => {
  await session(page);
  let submissions = 0;
  await page.route("**/api/auth/change-password", route => { submissions++; return route.fulfill({ status: 204 }); });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/profile");
  await expect(page.getByRole("heading", { name: "Hồ sơ cá nhân" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByLabel("Mật khẩu hiện tại", { exact: true }).fill("Password1!");
  const longPassword = `Ab1!${"ộ".repeat(24)}`;
  await page.getByLabel("Mật khẩu mới", { exact: true }).fill(longPassword);
  await page.getByLabel("Xác nhận mật khẩu mới", { exact: true }).fill(longPassword);
  await page.getByRole("button", { name: "Cập nhật mật khẩu" }).click();
  await expect(page.getByRole("alert")).toContainText("Tối đa 72 byte UTF-8");
  expect(submissions).toBe(0);
});

test("feedback refresh recovers from a service error and long comments fit mobile", async ({ page }) => {
  await session(page);
  let available = false;
  await page.route("**/api/feedback/mine", route => available
    ? route.fulfill({ json: [{ id: "feedback-1", scan_id: scanId, user_id: "user-1", feedback_type: "false_positive", status: "resolved", created_at: record.created_at,
      comment: `https://example.com/${"long-comment".repeat(60)}`, resolution_note: "Reviewed by the administrator." }] })
    : route.fulfill({ status: 503, json: { detail: "Feedback temporarily unavailable" } }));
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/reports");
  await expect(page.getByRole("alert")).toContainText("Feedback temporarily unavailable");
  available = true;
  await page.getByRole("button", { name: "Làm mới phản hồi" }).click();
  await expect(page.getByText("Reviewed by the administrator.", { exact: false })).toBeVisible();
  await expect(page.getByRole("alert")).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole("link", { name: /Xem lượt quét/ }).click();
  await page.getByRole("link", { name: /Quay lại phản hồi của tôi/ }).click();
  await expect(page).toHaveURL(/\/reports$/);
});
