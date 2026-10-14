// DOM smoke test with Chrome APIs stubbed; this does not simulate permission prompts.
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { readFile, mkdir } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { chromium } from "../../phishdetect-frontend/node_modules/@playwright/test/index.mjs";

const root = new URL("../", import.meta.url);
const names = new Set(["popup.html", "popup.js", "popup.css", "lib.mjs"]);
const server = createServer(async (request, response) => {
  const name = new URL(request.url, "http://localhost").pathname.slice(1);
  if (!names.has(name)) { response.writeHead(404).end(); return; }
  response.writeHead(200, { "Content-Type": name.endsWith(".html") ? "text/html" : name.endsWith(".css") ? "text/css" : "application/javascript" });
  response.end(await readFile(new URL(name, root)));
});
await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
let browser;
try {
  browser = await chromium.launch({ channel: "msedge", headless: true });
  const page = await browser.newPage({ viewport: { width: 390, height: 1000 } });
  const errors = []; page.on("pageerror", error => errors.push(error.message));
  await page.addInitScript(() => {
    window.extensionSettings = JSON.parse(localStorage.getItem("extension-settings") || "{}");
    window.permissionRequests = [];
    window.permissionRemovals = [];
    window.chrome = {
      storage: {
        local: {
          get: async () => window.extensionSettings,
          set: async value => {
            Object.assign(window.extensionSettings, value);
            localStorage.setItem("extension-settings", JSON.stringify(window.extensionSettings));
            window.savedSettings = value;
          },
        },
        onChanged: { addListener: listener => { window.storageListener = listener; } },
      },
      tabs: {
        query: async () => [{ id: 7, url: window.activeUrl || "https://example.com/verify" }],
        create: async options => { window.openedTab = options.url; },
      },
      permissions: {
        request: async value => { window.permissionRequests.push(value); return true; },
        contains: async () => false,
        remove: async value => { window.permissionRemovals.push(value); return true; },
      },
      runtime: {
        sendMessage: async message => {
          if (message.type === "GET_ACTIVE_STATE") return {
            settings: {
              apiBase: "http://127.0.0.1:18000",
              webBase: "http://127.0.0.1:18000",
              autoUrlScan: Boolean(window.extensionSettings.autoUrlScan),
              autoEmailScan: Boolean(window.extensionSettings.autoEmailScan),
            },
            tab: { id: 7, url: window.activeUrl || "https://example.com/verify" },
            urlState: null,
            emailState: window.emailState || null,
          };
          if (message.type === "AUTO_EMAIL_ENABLED") {
            return window.failGmailEnable
              ? { status: "error", message: "Cannot access contents of the page." }
              : { ok: true, gmailTabs: 1 };
          }
          return { ok: true };
        },
      },
    };
  });
  let calls = 0;
  await page.route("http://127.0.0.1:18000/api/v1/scan", async route => {
    calls += 1;
    assert.deepEqual(route.request().postDataJSON(), { url: "https://example.com/verify" });
    await route.fulfill({ json: { url: "https://example.com/verify", is_phishing: true, result_label: "phishing", risk_score: 0.93, model_version: "c3-url:seed0-v2", guest_share_token: "signed.share.token.value.123456789012345678901234", details: { provider: "c3_url", scope: "URL channel", threshold: 0.5, caveat: "<img src=x onerror=alert(1)>", top_factors: [{ feature: "domain_entropy", shap_value: 0.4 }] } } });
  });
  await page.route("http://127.0.0.1:18000/health", async route => {
    await route.fulfill({ status: 200, headers: { "access-control-allow-origin": "*" }, json: { status: "ok" } });
  });
  await page.route("http://127.0.0.1:18000/api/email-engine", async route => {
    await route.fulfill({
      status: 200,
      headers: { "access-control-allow-origin": "*" },
      json: { provider: "c3", default_model: "c3-ft", status: "ready", message: "C3-Phish is connected." },
    });
  });
  await page.goto(`http://127.0.0.1:${server.address().port}/popup.html`);
  await page.locator("#url").waitFor();
  assert.equal(await page.locator("#auto-url").isChecked(), false);
  assert.equal(await page.locator("#auto-email").isChecked(), false);
  await page.locator("#auto-url").check();
  assert.equal(await page.locator("#auto-url").isChecked(), true);
  await page.locator("#auto-email").click();
  assert.equal(await page.locator("#email-consent").isVisible(), true);
  assert.equal(await page.locator("#auto-email").isChecked(), false);
  await page.locator("#confirm-email").click();
  assert.equal(await page.locator("#auto-email").isChecked(), true);
  assert.equal(await page.evaluate(() => window.permissionRequests.length), 2);
  assert.deepEqual(await page.evaluate(() => window.permissionRequests[1]), {
    permissions: ["scripting"],
    origins: ["https://mail.google.com/*", "http://127.0.0.1/*"],
  });
  await page.locator("#auto-email").uncheck();
  await page.locator("#auto-url").uncheck();
  assert.equal(await page.evaluate(() => window.permissionRemovals.length), 0, "The worker handles permission removal after a toggle is disabled");
  assert.equal(await page.locator("#url").inputValue(), "https://example.com/verify");
  assert.equal(calls, 0, "Opening the popup must not submit a scan");
  await page.locator("#scan").click();
  await page.locator("#result:not([hidden])").waitFor();
  assert.equal(await page.locator("#verdict").innerText(), "Phát hiện dấu hiệu lừa đảo");
  assert.equal(await page.locator("#score").innerText(), "0.9300");
  assert.equal(await page.locator("#explanation").isVisible(), true, "XGBoost TreeSHAP factors should be presented");
  const factorText = await page.locator("#factors").innerText();
  assert.match(factorText, /Độ hỗn loạn ký tự tên miền/i);
  assert.match(factorText, /\+0\.4000 log-odds/i);
  assert.match(await page.locator("#facts").innerText(), /Chỉ tín hiệu URL/);
  assert.equal(await page.locator(".feed-match").count(), 0);
  assert.equal(await page.locator("#caveat img").count(), 0, "Server text must not become HTML");
  assert.equal(await page.locator("#caveat").innerText(), "<img src=x onerror=alert(1)>");
  await page.locator("#view-details").click();
  assert.equal(await page.evaluate(() => window.openedTab), "http://127.0.0.1:18000/shared-scan#signed.share.token.value.123456789012345678901234");
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
  await mkdir(new URL("test-results/", root), { recursive: true });
  await page.screenshot({ path: fileURLToPath(new URL("test-results/popup.png", root)), fullPage: true });
  await page.locator(".settings summary").click();
  await page.locator("#check-api").click();
  await page.getByText("Kết nối được tới http://127.0.0.1:18000; API, cơ sở dữ liệu, cache và C3-Phish đều sẵn sàng.").waitFor();
  assert.deepEqual(await page.evaluate(() => window.permissionRequests[2]), {
    origins: ["http://127.0.0.1/*"],
  });
  const priorSettings = await page.evaluate(() => JSON.parse(localStorage.getItem("extension-settings") || "{}"));
  await page.locator("#api").fill("https://example.net");
  await page.getByRole("button", { name: "Lưu địa chỉ" }).click();
  assert.match(await page.locator("#error").innerText(), /localhost hoặc 127/);
  assert.deepEqual(await page.evaluate(() => JSON.parse(localStorage.getItem("extension-settings") || "{}")), priorSettings);
  assert.equal(calls, 1);
  await page.locator("#url").fill("javascript:alert(1)");
  await page.locator("#scan").click();
  assert.equal(calls, 1);
  await page.evaluate(() => {
    window.activeUrl = "https://mail.google.com/mail/u/0/#inbox/message-1";
    window.emailState = {
      status: "suspicious",
      kind: "email",
      result: {
        scan_id: "email-scan-1", scan_type: "email", result_label: "suspicious",
        confidence_score: 0.64, risk_level: "medium", detection_method: "ml",
        model_version: "c3:c3-ft:seed0-v2", processing_time_ms: 42,
        analysis: {
          provider: "c3", zone: 1, decided_by: "stage 2", p_stage1: 0.6, p_stage2: 0.64,
          flag_alpha_1pct: true, "flag_alpha_0.1pct": false,
          explain: {
            channels: { Text: 0.2 },
            text_terms: [{ term: "verify", weight: 0.4 }],
            url_factors: [{ feature: "url_length", contrib: 0.1 }],
          },
        },
      },
    };
    window.storageListener({ latestEmail: { newValue: window.emailState } }, "session");
  });
  await page.getByText("Email đang mở trong Gmail", { exact: true }).waitFor();
  assert.equal(await page.locator("#verdict").innerText(), "Hãy thận trọng");
  assert.equal(await page.locator("#score").innerText(), "0.6400");
  assert.match(await page.locator("#facts").innerText(), /Tầng 2/);
  assert.match(await page.locator("#facts").innerText(), /42 ms/);
  assert.equal(await page.locator("#explanation").isVisible(), true);
  assert.match(await page.locator("#factors").innerText(), /Văn bản email/);
  await page.evaluate(() => { window.failGmailEnable = true; });
  await page.locator("#auto-email").click();
  await page.locator("#confirm-email").click();
  await page.getByText(/Chrome không cho phép PhishDetect truy cập tab Gmail/).waitFor();
  assert.equal(await page.locator("#auto-email").isChecked(), false,
    "A failed Gmail injection must roll back the enabled setting.");
  assert.deepEqual(errors, []);
  console.log("Popup DOM smoke passed: manual scan, response rendering, API health check, Gmail permission and injection errors. Chrome permissions are stubbed.");
} finally {
  if (browser) await browser.close();
  await new Promise(resolve => server.close(resolve));
}
