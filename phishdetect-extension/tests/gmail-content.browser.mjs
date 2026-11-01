import assert from "node:assert/strict";
import { createServer } from "node:http";
import { chromium } from "../../phishdetect-frontend/node_modules/@playwright/test/index.mjs";
import { fileURLToPath } from "node:url";

const contentScript = fileURLToPath(new URL("../gmail-content.js", import.meta.url));
const overlayScript = fileURLToPath(new URL("../overlay-ui.js", import.meta.url));

// Synthetic scores verify message ownership, not C3 accuracy. No backend is called.
async function checkGmailRaces(browser, origin) {
  const page = await browser.newPage();
  page.setDefaultTimeout(5000);
  await page.addInitScript(() => {
    window.pendingScans = [];
    window.shownResults = [];
    window.__phishDetectOverlayManager = {
      clear() {}, showScanning() {},
      showResult(kind, state) { window.shownResults.push(state); },
    };
    window.chrome = { runtime: {
      onMessage: { addListener() {}, removeListener() {} },
      sendMessage(message) {
        if (message.type !== "GMAIL_EMAIL_OPEN") return Promise.resolve({});
        return new Promise((resolve, reject) => window.pendingScans.push({ message, resolve, reject }));
      },
    } };
  });
  await page.goto(origin);
  await page.addScriptTag({ path: contentScript });
  const count = () => page.evaluate(() => window.pendingScans.length);
  const open = async body => {
    const before = await count();
    await page.evaluate(body => {
      document.querySelector(".a3s").textContent = body;
      location.hash = "#inbox/same-thread";
    }, body);
    await page.waitForFunction(n => window.pendingScans.length === n + 1, before);
    return before;
  };
  const finish = (index, marker, score) => page.evaluate(({ index, marker, score }) => {
    window.pendingScans[index].resolve({ status: score < .5 ? "safe" : "malicious",
      marker, result: { confidence_score: score } });
  }, { index, marker, score });
  const visible = marker => page.waitForFunction(marker => window.shownResults.at(-1)?.marker === marker, marker);

  const a = await open("Message A");
  await finish(a, "A-first", .11); await visible("A-first");
  const b = await open("Message B");
  const aAgain = await open("Message A");
  await finish(aAgain, "A-fresh", .12); await visible("A-fresh");
  await finish(b, "B-late", .89);
  await page.waitForTimeout(50);
  assert.equal(await page.evaluate(() => window.shownResults.at(-1).marker), "A-fresh",
    "G1: A -> B pending -> A reopened -> B late must leave A visible.");

  const debounce = await open("Pending during debounce");
  await page.evaluate(index => {
    document.querySelector(".a3s").textContent = "Changed before debounce";
    window.pendingScans[index].resolve({ status: "malicious", marker: "stale-debounce" });
  }, debounce);
  await page.waitForFunction(n => window.pendingScans.length === n + 2, debounce);
  assert.equal(await page.evaluate(() => window.shownResults.some(r => r.marker === "stale-debounce")), false,
    "A response arriving before the next debounced scan must check the current DOM.");
  await finish(debounce + 1, "after-debounce", .21); await visible("after-debounce");

  const collisionA = await open("Collision Ab");
  await finish(collisionA, "collision-A", .11); await visible("collision-A");
  const collisionB = await open("Collision BA");
  assert.equal(collisionB, collisionA + 1, "G2: the known 32-bit collision must submit two distinct payloads.");
  await finish(collisionB, "collision-B", .89); await visible("collision-B");
  assert.deepEqual(await page.evaluate(() => window.pendingScans.slice(-2).map(r => r.message.email.body)),
    ["Collision Ab", "Collision BA"]);

  await page.evaluate(() => { location.hash = "#inbox"; });
  await page.waitForTimeout(150);
  await page.evaluate(() => { const now = Date.now(); Date.now = () => now + 60 * 60 * 1000; });
  const reopened = await open("Collision BA");
  assert.equal(reopened, collisionB + 1, "G3: reopening after an hour must request a new result.");
  await finish(reopened, "after-hour", .32); await visible("after-hour");
  await page.evaluate(() => {
    for (let i = 0; i < 20; i++) document.body.append(document.createElement("span"));
  });
  await page.waitForTimeout(1000);
  assert.equal(await count(), reopened + 1, "Unchanged email plus unrelated DOM updates must not rescan.");

  const failing = await open("Request that will fail");
  await page.evaluate(index => {
    document.querySelector(".a3s").textContent = "Replacement for failed request";
    window.pendingScans[index].reject(new Error("Synthetic transport failure"));
  }, failing);
  await page.waitForFunction(n => window.pendingScans.length === n + 2, failing);
  assert.equal(await page.evaluate(() => window.shownResults.some(r => r.status === "error")), false,
    "A late transport error must not replace another email either.");
  await finish(failing + 1, "replacement", .25); await visible("replacement");
  await page.evaluate(() => window.__phishDetectGmailController.stop());
  await page.close();
  console.log("Gmail G1/G2/G3 passed: late response/error, debounce, exact collision fixture, reopen, DOM dedup.");
}

const server = createServer((request, response) => {
  response.writeHead(200, { "Content-Type": "text/html" });
  response.end(`<!doctype html><html><body>
    <button id="gmail-background">Background action</button>
    <h2 class="hP">Account notice</h2>
    <span class="gD" email="sender@example.test">Sender</span>
    <div class="a3s">Please review this message.<div class="gmail_quote">Old quoted content</div></div>
  </body></html>`);
});
await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
let browser;
try {
  browser = await chromium.launch({ channel: "msedge", headless: true });
  await checkGmailRaces(browser, `http://127.0.0.1:${server.address().port}/`);
  const page = await browser.newPage();
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.addInitScript(() => {
    window.sentGmailMessages = [];
    window.gmailListeners = [];
    window.chrome = { runtime: {
      onMessage: {
        addListener: listener => window.gmailListeners.push(listener),
        removeListener: listener => { window.gmailListeners = window.gmailListeners.filter(value => value !== listener); },
      },
      sendMessage: async message => {
        window.sentGmailMessages.push(message);
        if (message.type === "GMAIL_EMAIL_OPEN") {
          if (message.email.body === "Please review this message.") {
            await new Promise(resolve => setTimeout(resolve, 900));
            return {
              status: "malicious",
              result: {
                scan_id: "old", result_label: "malicious", confidence_score: 0.99,
                risk_level: "high", model_version: "c3:c3-ft:seed0-v2",
                analysis: { provider: "c3", zone: 2 },
              },
            };
          }
          if (message.email.body === "backend offline") {
            return { status: "error", message: "Cannot reach the PhishDetect API at http://127.0.0.1:8000. Check the backend and saved API address in extension settings." };
          }
          if (message.email.body === "Legitimate update.") {
            return {
              status: "safe",
              result: {
                scan_id: "safe", result_label: "safe", confidence_score: 0.07,
                risk_level: "low", model_version: "c3:c3-ft:seed0-v2",
                analysis: { provider: "c3", zone: 0 },
              },
            };
          }
          return {
            status: "suspicious",
            result: {
              scan_id: "new", result_label: "suspicious", confidence_score: 0.64,
              risk_level: "medium", model_version: "c3:c3-ft:seed0-v2",
              analysis: {
                provider: "c3", zone: 1, decided_by: "stage 2", p_stage1: 0.6,
                p_stage2: 0.64, has_url: true, has_header: false, n_urls: 1,
                explain: {
                  channels: { Text: 0.2 },
                  text_terms: [{ term: "verify", weight: 0.4 }],
                  url_factors: [{ feature: "url_length", contrib: 0.1 }],
                },
              },
            },
          };
        }
        return { status: "error", message: message.message };
      },
    } };
  });
  await page.goto(`http://127.0.0.1:${server.address().port}/`);
  await page.addScriptTag({ path: overlayScript });
  await page.addScriptTag({ path: contentScript });
  await page.waitForTimeout(1000);
  assert.equal(await page.evaluate(() => window.sentGmailMessages.length), 0, "Inbox/list view is not scanned.");

  await page.evaluate(() => { location.hash = "#inbox/message-1"; });
  await page.waitForFunction(() => window.sentGmailMessages.some(message => message.type === "GMAIL_EMAIL_OPEN"));
  const first = await page.evaluate(() => window.sentGmailMessages.find(message => message.type === "GMAIL_EMAIL_OPEN"));
  assert.deepEqual(first.email, {
    subject: "Account notice",
    body: "Please review this message.",
    sender: "sender@example.test",
  });
  await page.evaluate(() => {
    document.querySelector("h2.hP").textContent = "Second message";
    document.querySelector(".a3s").textContent = "A different open email.";
    document.querySelector(".gD").setAttribute("email", "second@example.test");
    location.hash = "#search/query/message-2";
  });
  await page.waitForFunction(() => window.sentGmailMessages.filter(message => message.type === "GMAIL_EMAIL_OPEN").length === 2);
  const second = await page.evaluate(() => window.sentGmailMessages.filter(message => message.type === "GMAIL_EMAIL_OPEN")[1]);
  assert.equal(second.email.subject, "Second message");
  assert.equal(second.email.body, "A different open email.");
  await page.getByRole("heading", { name: "Hãy thận trọng" }).waitFor();
  await page.getByText("0.64").first().waitFor();
  await page.getByText("verify", { exact: true }).waitFor();
  await page.getByText("Header email gốc", { exact: true }).waitFor();
  await page.getByText("Chưa được cung cấp", { exact: true }).waitFor();
  await page.getByText("Chủ đề: Second message", { exact: true }).waitFor();
  await page.waitForTimeout(1000);
  assert.equal(await page.getByText("0.99").count(), 0,
    "A delayed result from the previous message must not replace the active message's verdict.");
  assert.equal(await page.evaluate(() => window.sentGmailMessages.filter(message => message.type === "GMAIL_EMAIL_OPEN").length), 2,
    "Gmail DOM updates must not repeatedly rescan the same message.");
  await page.locator("#gmail-background").click();
  assert.equal(await page.locator("#gmail-background").isVisible(), true, "Gmail stays interactive behind the notification.");
  await page.getByRole("button", { name: "Đóng thông báo" }).click();
  await page.waitForFunction(() => ![...document.documentElement.children].some(element => element.shadowRoot));
  await page.evaluate(() => { location.hash = "#inbox"; });
  await page.waitForTimeout(120);
  await page.waitForFunction(() => ![...document.documentElement.children].some(element => element.shadowRoot));
  await page.evaluate(() => { location.hash = "#search/query/message-2"; });
  await page.getByRole("heading", { name: "Hãy thận trọng" }).waitFor();
  assert.equal(await page.evaluate(() => window.sentGmailMessages.filter(message => message.type === "GMAIL_EMAIL_OPEN").length), 3,
    "Reopening the same message requests a fresh result because model identity cannot be verified.");
  await page.getByRole("button", { name: "Đóng thông báo" }).click();

  await page.evaluate(() => {
    document.querySelector("h2.hP").textContent = "Backend offline";
    document.querySelector(".a3s").textContent = "backend offline";
    location.hash = "#category/primary/message-offline";
  });
  await page.getByRole("heading", { name: "Không thể hoàn tất lượt quét" }).waitFor();
  await page.getByText(/Không thể kết nối tới API http:\/\/127\.0\.0\.1:8000/).waitFor();
  await page.getByText(/không phải là kết quả an toàn/i).waitFor();
  await page.getByRole("button", { name: "Đóng thông báo" }).click();

  await page.evaluate(() => {
    document.querySelector(".a3s").textContent = "";
    location.hash = "#inbox/message-3";
  });
  await page.waitForFunction(() => window.sentGmailMessages.some(message => message.type === "GMAIL_READ_ERROR"));
  assert.equal(await page.evaluate(() => window.sentGmailMessages.filter(message => message.type === "GMAIL_EMAIL_OPEN").length), 4,
    "Unreadable email content must not be sent to the API.");
  await page.getByRole("heading", { name: "Không thể hoàn tất lượt quét" }).waitFor();
  await page.getByText(/Không có dữ liệu nào được gửi/).waitFor();

  await page.evaluate(() => {
    document.querySelector("h2.hP").textContent = "Legitimate update";
    document.querySelector(".a3s").textContent = "Legitimate update.";
    location.hash = "#category/primary/message-safe";
  });
  await page.waitForFunction(() => window.sentGmailMessages.filter(message => message.type === "GMAIL_EMAIL_OPEN").length === 5);
  await page.getByRole("heading", { name: "Không phát hiện mối đe dọa" }).waitFor();
  assert.equal(await page.evaluate(() => window.sentGmailMessages.filter(message => message.type === "GMAIL_EMAIL_OPEN").length), 5,
    "A safe result shows a non-blocking notification without repeat submissions.");
  await page.evaluate(() => {
    document.querySelector(".a3s").textContent = "A new reply arrived inside the same Gmail conversation.";
  });
  await page.waitForFunction(() => window.sentGmailMessages.filter(message => message.type === "GMAIL_EMAIL_OPEN").length === 6, null, { timeout: 3000 });
  await page.getByRole("heading", { name: "Hãy thận trọng" }).waitFor();
  assert.equal(await page.evaluate(() => window.sentGmailMessages.filter(message => message.type === "GMAIL_EMAIL_OPEN").at(-1).email.body),
    "A new reply arrived inside the same Gmail conversation.",
    "A changed visible message in the same Gmail thread must not reuse the older reply's verdict.");
  const beforeLinks = await page.evaluate(() => window.sentGmailMessages.filter(message => message.type === "GMAIL_EMAIL_OPEN").length);
  await page.evaluate(() => {
    document.querySelector(".a3s").innerHTML = '<p>Review <a href="https://example.test/verify?x=1&amp;y=2" onclick="window.bad=true">https://microsoft.com</a>.</p><img src="data:," onerror="window.bad=true"><span style="display:none">hidden secret</span><div class="gmail_quote"><a href="https://old.test">quoted</a></div>';
  });
  await page.waitForFunction(n => window.sentGmailMessages.filter(message => message.type === "GMAIL_EMAIL_OPEN").length === n + 1, beforeLinks);
  const linked = await page.evaluate(() => window.sentGmailMessages.filter(message => message.type === "GMAIL_EMAIL_OPEN").at(-1).email);
  assert.match(linked.body, /<a href="https:\/\/example\.test\/verify\?x=1&amp;y=2">https:\/\/microsoft\.com<\/a>/);
  assert.doesNotMatch(linked.body, /onclick|onerror|<img|hidden secret|old\.test|quoted/);
  assert.equal(Object.hasOwn(linked, "raw"), false, "Do not invent MIME headers.");
  await page.evaluate(() => document.querySelector('.a3s a').setAttribute('href', 'https://example.test/changed-target'));
  await page.waitForFunction(n => window.sentGmailMessages.filter(message => message.type === "GMAIL_EMAIL_OPEN").length === n + 2, beforeLinks);
  assert.match(await page.evaluate(() => window.sentGmailMessages.filter(message => message.type === "GMAIL_EMAIL_OPEN").at(-1).email.body), /changed-target/);
  await page.evaluate(() => [...window.gmailListeners].forEach(listener => listener({ type: "DISABLE_GMAIL" })));
  assert.equal(await page.evaluate(() => window.gmailListeners.length), 0, "Disabling Gmail protection removes its listeners.");
  assert.deepEqual(errors, [], "Gmail extraction and overlays must not throw.");
  console.log("Gmail content smoke passed: open-message only, quoted text removed, route changes, deduplication and read errors.");
} finally {
  if (browser) await browser.close();
  await new Promise(resolve => server.close(resolve));
}
