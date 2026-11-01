import assert from "node:assert/strict";
import { createServer } from "node:http";
import { chromium } from "../../phishdetect-frontend/node_modules/@playwright/test/index.mjs";
import { fileURLToPath } from "node:url";

const guardScript = fileURLToPath(new URL("../page-guard.js", import.meta.url));
const overlayScript = fileURLToPath(new URL("../overlay-ui.js", import.meta.url));
const server = createServer((request, response) => {
  response.writeHead(200, { "Content-Type": "text/html" });
  response.end('<!doctype html><html><body><p>Page content</p><button id="background-action" onclick="window.backgroundClicked=true">Click behind</button></body></html>');
});
await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
let browser;
try {
  browser = await chromium.launch({ channel: "msedge", headless: true });
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.addInitScript(() => {
    window.guardCalls = [];
    window.guardListeners = [];
    window.chrome = {
      storage: { local: { get: async () => ({ autoUrlScan: true }) } },
      runtime: {
        onMessage: {
          addListener: listener => window.guardListeners.push(listener),
          removeListener: listener => { window.guardListeners = window.guardListeners.filter(value => value !== listener); },
        },
        sendMessage: async message => {
          window.guardCalls.push(message);
          if (message.url.includes("/error")) return { status: "error", message: "Backend offline." };
          if (message.url.includes("/danger")) return {
            status: "malicious",
            redacted: true,
            url: message.url.split(/[?#]/, 1)[0],
            result: {
              result_label: "phishing", risk_score: 0.91, model_version: "c3-url:seed0-v2",
              details: {
                provider: "c3_url", scope: "url_channel", threshold: 0.5,
                top_factors: [{ feature: "domain_entropy", shap_value: 0.42 }],
              },
            },
          };
          return { status: "safe", url: message.url, result: { result_label: "safe" } };
        },
      },
    };
  });
  await page.goto(`http://127.0.0.1:${server.address().port}/safe`);
  await page.addScriptTag({ path: overlayScript });
  await page.addScriptTag({ path: guardScript });
  await page.waitForFunction(() => window.guardCalls.some(call => call.type === "PAGE_GUARD_SCAN"));
  await page.getByRole("heading", { name: "Không phát hiện mối đe dọa" }).waitFor();
  const overlayBox = await page.locator("html > div").evaluate(element => {
    const rect = element.getBoundingClientRect();
    return { left: rect.left, top: rect.top, width: rect.width, pointerEvents: getComputedStyle(element).pointerEvents };
  });
  assert.equal(overlayBox.pointerEvents, "none", "The overlay host must not intercept interaction outside its card.");
  assert.ok(overlayBox.left > 400 && overlayBox.top < 30, "The notification is positioned in the upper-right corner.");
  await page.locator("#background-action").click();
  assert.equal(await page.evaluate(() => window.backgroundClicked), true, "The page remains interactive behind the notification.");
  assert.match(await page.locator("body").innerText(), /Page content/);
  await page.waitForTimeout(7200);
  await page.locator("html > div").evaluate(element => {
    if (!element.shadowRoot.querySelector(".card").classList.contains("minimized")) throw new Error("Safe notification did not auto-collapse.");
  });
  await page.getByRole("button", { name: "Mở rộng thông báo" }).click();

  await page.evaluate(() => {
    history.pushState({}, "", "/danger?private=fixture#fragment");
    window.guardListeners.forEach(listener => listener({ type: "PAGE_GUARD_ROUTE", url: location.href }));
  });
  await page.getByRole("heading", { name: "Phát hiện dấu hiệu lừa đảo" }).waitFor();
  await page.getByText("domain_entropy", { exact: true }).waitFor();
  await page.getByText("0.9100", { exact: true }).waitFor();
  await page.getByText(/Điểm và nhãn áp dụng cho URL đã xử lý/).waitFor();
  assert.equal(await page.locator(".target").innerText(), `http://127.0.0.1:${server.address().port}/danger`,
    "The overlay must display the URL actually analyzed, not the original query or fragment.");
  await page.getByRole("button", { name: "Thu gọn thông báo" }).click();
  await page.locator("html > div").evaluate(element => {
    if (!element.shadowRoot.querySelector(".card").classList.contains("minimized")) throw new Error("Notification did not minimize.");
  });
  await page.getByRole("button", { name: "Mở rộng thông báo" }).click();
  await page.getByRole("button", { name: "Đóng thông báo" }).click();
  await page.waitForFunction(() => ![...document.documentElement.children].some(element => element.shadowRoot));
  assert.equal(await page.evaluate(() => window.guardCalls.filter(call => call.type === "PAGE_GUARD_CONTINUE").length), 0);

  await page.evaluate(() => {
    history.pushState({}, "", "/error");
    window.guardListeners.forEach(listener => listener({ type: "PAGE_GUARD_ROUTE", url: location.href }));
  });
  await page.getByRole("heading", { name: "Không thể hoàn tất lượt quét" }).waitFor();
  await page.getByText(/không phải là kết quả an toàn/i).waitFor();
  await page.getByRole("button", { name: "Đóng thông báo" }).click();
  await page.waitForFunction(() => ![...document.documentElement.children].some(element => element.shadowRoot));

  assert.equal(await page.evaluate(() => window.guardCalls.filter(call => call.type === "PAGE_GUARD_SCAN").length), 3);
  await page.evaluate(() => [...window.guardListeners].forEach(listener => listener({ type: "DISABLE_URL_GUARD" })));
  assert.equal(await page.evaluate(() => window.guardListeners.length), 0, "Disabling URL protection removes its listeners.");
  assert.deepEqual(errors, [], "Overlay rendering must not throw in scanning or result states.");
  console.log("URL guard smoke passed: non-blocking corner notification, real result details, user controls, SPA updates, and explicit offline state.");
} finally {
  if (browser) await browser.close();
  await new Promise(resolve => server.close(resolve));
}
