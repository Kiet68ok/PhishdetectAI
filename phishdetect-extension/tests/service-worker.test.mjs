import test from "node:test";
import assert from "node:assert/strict";

const listeners = {};
const storedLocal = { autoUrlScan: true, autoEmailScan: true, apiBase: "http://127.0.0.1:18000" };
const session = new Map();
const tabs = new Map([
  [1, { id: 1, active: true, url: "https://example.test/start?account=private#token" }],
  [2, { id: 2, active: false, url: "https://other.test/page" }],
]);
let activeTabId = 1;
let failGmailInjection = false;
let denyApiPermission = false;
let urlIdentity = "a".repeat(64);
const requests = [];
const badges = [];
const openedTabs = [];
const tabMessages = [];

function event(name) {
  return { addListener: callback => { listeners[name] = callback; } };
}

globalThis.chrome = {
  storage: {
    local: {
      get: async defaults => ({ ...defaults, ...storedLocal }),
      set: async values => Object.assign(storedLocal, values),
    },
    session: {
      get: async key => typeof key === "string" ? { [key]: session.get(key) } :
        key === null ? Object.fromEntries(session) : {},
      set: async values => Object.entries(values).forEach(([key, value]) => session.set(key, value)),
      remove: async key => (Array.isArray(key) ? key : [key]).forEach(value => session.delete(value)),
    },
  },
  permissions: {
    contains: async permission => !(denyApiPermission &&
      permission.origins?.includes("http://127.0.0.1/*")),
    remove: async () => true,
    onAdded: event("permissionsAdded"),
    onRemoved: event("permissionsRemoved"),
  },
  tabs: {
  create: async options => openedTabs.push(options),
    get: async id => tabs.get(id),
    query: async query => {
      const all = [...tabs.values()];
      if (query?.active) return all.filter(tab => tab.id === activeTabId);
      if (query?.url) return all.filter(tab => tab.url.startsWith("https://mail.google.com/"));
      return all;
    },
    sendMessage: async (tabId, message) => { tabMessages.push({ tabId, message }); return {}; },
    onActivated: event("tabActivated"),
    onUpdated: event("tabUpdated"),
    onRemoved: event("tabRemoved"),
  },
  scripting: {
    executeScript: async () => {
      if (failGmailInjection) throw new Error("Cannot access contents of the page.");
      return [];
    },
    getRegisteredContentScripts: async ({ ids }) => ids.includes("phishdetect-url-guard") && globalThis.urlGuardRegistered
      ? [{ id: "phishdetect-url-guard" }] : [],
    registerContentScripts: async scripts => {
      globalThis.urlGuardRegistered = scripts.some(script => script.id === "phishdetect-url-guard");
      globalThis.registeredGuard = scripts[0];
    },
    unregisterContentScripts: async () => { globalThis.urlGuardRegistered = false; },
  },
  action: {
    setBadgeText: async value => badges.push(value),
    setBadgeBackgroundColor: async () => {},
    setTitle: async () => {},
  },
  runtime: {
    onMessage: event("message"),
    onInstalled: event("installed"),
    onStartup: event("startup"),
  },
  webNavigation: {
    onCommitted: event("committed"),
    onHistoryStateUpdated: event("history"),
    onReferenceFragmentUpdated: event("fragment"),
  },
};

globalThis.fetch = async (url, options) => {
  if (url.endsWith("/api/url-engine")) return { ok: true, json: async () => ({ status: "ready", provider: "c3_url", inference_fingerprint: urlIdentity }) };
  const body = JSON.parse(options.body);
  requests.push({ url, body });
  const result = url.endsWith("/api/check-email")
    ? {
        scan_id: "email-scan-id", scan_type: "email", result_label: "suspicious",
        confidence_score: 0.64, risk_level: "medium", model_version: "c3:c3-ft:seed0-v2",
        processing_time_ms: 41, created_at: "2026-10-12T00:00:00Z",
        guest_share_token: "signed.share.token.value.123456789012345678901234",
        input_data: "private email content",
        analysis: { provider: "c3", zone: 1, explain: { text_terms: [{ term: "verify", weight: 0.4 }] } },
      }
    : {
        url: body.url, is_phishing: false, risk_score: 0.2,
        details: { provider: "c3_url", threshold: 0.5, inference_fingerprint: urlIdentity },
      };
  return { ok: true, json: async () => result };
};

await import("../service-worker.js");

function send(message, sender = {}) {
  return new Promise((resolve, reject) => {
    const keepAlive = listeners.message(message, sender, resolve);
    if (keepAlive !== true) reject(new Error("The service worker did not keep the message channel open."));
  });
}

const delay = milliseconds => new Promise(resolve => setTimeout(resolve, milliseconds));

test("navigation, SPA routes, tab changes, deduplication and Gmail scan use real API contracts", async () => {
  listeners.committed({ tabId: 1, frameId: 0, url: tabs.get(1).url });
  await delay(550);
  assert.equal(requests.length, 1);
  assert.equal(requests[0].url, "http://127.0.0.1:18000/api/v1/scan");
  assert.deepEqual(requests[0].body, { url: "https://example.test/start" });
  assert.equal(session.get("tab:1").status, "safe");
  assert.equal(session.get("tab:1").redacted, true);

  tabs.set(1, { id: 1, active: true, url: "https://example.test/next?private=1" });
  listeners.history({ tabId: 1, frameId: 0, url: "https://example.test/next?private=1" });
  await delay(550);
  assert.equal(requests.length, 2);
  assert.deepEqual(requests[1].body, { url: "https://example.test/next" });

  listeners.history({ tabId: 1, frameId: 0, url: "https://example.test/next?private=1" });
  await delay(550);
  assert.equal(requests.length, 2, "Repeated route updates must not rescan the same URL.");

  activeTabId = 2;
  tabs.set(2, { id: 2, active: true, url: "https://other.test/page" });
  listeners.tabActivated({ tabId: 2, windowId: 1 });
  await delay(550);
  assert.equal(requests.length, 3, "Switching tabs checks the newly active URL.");
  assert.deepEqual(requests[2].body, { url: "https://other.test/page" });

  tabs.set(2, { id: 2, active: true, url: "chrome://settings" });
  listeners.history({ tabId: 2, frameId: 0, url: "chrome://settings" });
  await delay(550);
  assert.equal(requests.length, 3, "Browser-internal pages must not be sent to the API.");

  const email = { sender: "notify@example.test", subject: "Review", body: "Please review this message." };
  const sender = { tab: { id: 3 }, url: "https://mail.google.com/mail/u/0/#inbox/message-1" };
  const gmailUrlState = await send({ type: "PAGE_GUARD_SCAN", url: sender.url }, sender);
  assert.equal(gmailUrlState.status, "suppressed");
  assert.equal(requests.length, 3, "Auto Email Scan suppresses a duplicate URL scan of Gmail.");
  const first = await send({ type: "GMAIL_EMAIL_OPEN", email }, sender);
  assert.equal(first.status, "suspicious");
  assert.deepEqual(requests[3], {
    url: "http://127.0.0.1:18000/api/check-email",
    body: email,
  });
  const repeated = await send({ type: "GMAIL_EMAIL_OPEN", email }, sender);
  assert.equal(repeated.status, "suspicious");
  assert.equal(requests.length, 5, "Completed email results cannot be reused without a verifiable model identity.");
  assert.equal(session.get("email:3").status, "suspicious");
  assert.equal(session.get("email:3").result.analysis.explain, undefined,
    "Email explanation text must not be persisted in extension storage.");
  assert.equal(session.get("email:3").result.input_data, undefined,
    "The API's echoed email content must not be persisted in extension storage.");
  denyApiPermission = true;
  try {
    const beforeDeniedScan = requests.length;
    const denied = await send({
      type: "GMAIL_EMAIL_OPEN",
      email: { ...email, subject: "Permission check", body: "Must not be sent without local API access." },
    }, sender);
    assert.equal(denied.status, "error");
    assert.match(denied.message, /does not have permission to connect to the local API/);
    assert.equal(requests.length, beforeDeniedScan, "Email text is not sent before local API permission is granted.");
  } finally {
    denyApiPermission = false;
  }
  const opened = await send({
    type: "OPEN_SHARED_SCAN",
    token: session.get("email:3").result.guest_share_token,
  }, sender);
  assert.deepEqual(opened, { ok: true });
  assert.equal(openedTabs[0].url, "http://127.0.0.1:18000/shared-scan#signed.share.token.value.123456789012345678901234");

  const priorFetch = globalThis.fetch;
  globalThis.fetch = async () => { throw new TypeError("Failed to fetch"); };
  try {
    const offline = await send({
      type: "GMAIL_EMAIL_OPEN",
      email: { ...email, subject: "Offline diagnostic", body: "Unique offline test body." },
    }, sender);
    assert.equal(offline.status, "error");
    assert.match(offline.message, /127\.0\.0\.1:18000/);
  } finally {
    globalThis.fetch = priorFetch;
  }

  const rejected = await send({ type: "GMAIL_EMAIL_OPEN", email }, {
    tab: { id: 3 }, url: "https://example.test/",
  });
  assert.equal(rejected.status, "unknown");
  assert.equal(badges.some(value => value.text === "?"), false, "A suspicious email is shown in Gmail/popup, not as a tab URL badge.");
});

test("document-start guard registration and one-time continue bypass do not rescan or loop", async () => {
  globalThis.urlGuardRegistered = true;
  globalThis.registeredGuard = { js: ["page-guard.js"] };
  const enabled = await send({ type: "AUTO_URL_ENABLED" });
  assert.deepEqual(enabled, { ok: true });
  assert.equal(globalThis.registeredGuard.runAt, "document_start");
  assert.deepEqual(globalThis.registeredGuard.matches, ["http://*/*", "https://*/*"]);
  assert.deepEqual(globalThis.registeredGuard.js, ["overlay-ui.js", "page-guard.js"]);

  const url = "https://danger.test/login";
  const before = requests.length;
  tabs.set(1, { id: 1, active: true, url });
  const sender = { tab: { id: 1 }, url };
  const bypass = await send({ type: "PAGE_GUARD_CONTINUE", url }, sender);
  assert.deepEqual(bypass, { ok: true });
  const state = await send({ type: "PAGE_GUARD_SCAN", url }, sender);
  assert.equal(state.status, "bypassed");
  assert.equal(requests.length, before, "A confirmed one-time bypass must not trigger another API scan.");
});

test("unknown URL verdicts do not turn into safe state", async () => {
  tabs.set(1, { id: 1, active: true, url: "https://unknown.test/" });
  const priorFetch = globalThis.fetch;
  globalThis.fetch = async () => ({
    ok: true,
    json: async () => ({
      url: "https://unknown.test/", is_phishing: false, result_label: "unknown",
      risk_score: 0.1, details: {},
    }),
  });
  try {
    const state = await send({
      type: "PAGE_GUARD_SCAN",
      url: "https://unknown.test/",
    }, { tab: { id: 1 }, url: "https://unknown.test/" });
    assert.equal(state.status, "error", "Invalid backend labels are rejected instead of treated as safe.");
  } finally {
    globalThis.fetch = priorFetch;
  }
});

test("backend offline remains an explicit URL error instead of a safe result", async () => {
  const priorFetch = globalThis.fetch;
  globalThis.fetch = async () => { throw new TypeError("Failed to fetch"); };
  try {
    const url = "https://offline.test/";
    tabs.set(1, { id: 1, active: true, url });
    const state = await send({ type: "PAGE_GUARD_SCAN", url }, { tab: { id: 1 }, url });
    assert.equal(state.status, "error");
    assert.match(state.message, /Cannot reach the PhishDetect API/);
    assert.match(state.message, /127\.0\.0\.1:18000/);
  } finally {
    globalThis.fetch = priorFetch;
  }
});

test("Gmail enable reports content-script injection failures instead of claiming success", async () => {
  tabs.set(5, { id: 5, active: false, url: "https://mail.google.com/mail/u/0/#inbox/message-5" });
  failGmailInjection = true;
  try {
    const result = await send({ type: "AUTO_EMAIL_ENABLED" });
    assert.equal(result.status, "error");
    assert.match(result.message, /Cannot access contents of the page/);
    assert.equal(session.get("email:5").status, "error");
  } finally {
    failGmailInjection = false;
    tabs.delete(5);
  }
});

test("Incognito tabs are not scanned unless Chrome reports explicit extension access", async () => {
  const url = "https://private.test/";
  tabs.set(4, { id: 4, incognito: true, url });
  const before = requests.length;
  const state = await send({ type: "PAGE_GUARD_SCAN", url }, { tab: { id: 4, incognito: true }, url });
  assert.equal(state.status, "unknown");
  assert.match(state.message, /Incognito scanning is unavailable/);
  assert.equal(requests.length, before);
});

test("Gmail Incognito checks work for both rejected and explicitly granted access", async () => {
  const url = "https://mail.google.com/mail/u/0/#inbox/private-message";
  const sender = { tab: { id: 6, incognito: true }, url };
  const email = { sender: "private@example.test", subject: "Private fixture", body: "Synthetic incognito email." };
  const before = requests.length;
  const denied = await send({ type: "GMAIL_EMAIL_OPEN", email }, sender);
  assert.equal(denied.status, "unknown");
  assert.match(denied.message, /Incognito email scanning is unavailable/);
  assert.equal(requests.length, before);
  chrome.extension = { isAllowedIncognitoAccess: callback => callback(true) };
  tabs.set(6, { ...sender.tab, url });
  try {
    assert.deepEqual(await send({ type: "AUTO_EMAIL_ENABLED" }), { ok: true, gmailTabs: 1 });
    assert.equal((await send({ type: "GMAIL_EMAIL_OPEN", email }, sender)).status, "suspicious");
    assert.equal(requests.length, before + 1);
  } finally {
    delete chrome.extension;
    tabs.delete(6);
  }
});

test("Gmail popup results belong to the active tab and open message", async () => {
  const url = "https://mail.google.com/mail/u/0/#inbox/tab-seven";
  tabs.set(7, { id: 7, url });
  tabs.set(8, { id: 8, url: "https://mail.google.com/mail/u/1/#inbox/tab-eight" });
  const sender = { tab: tabs.get(7), url };
  await send({ type: "GMAIL_EMAIL_OPEN", email: {
    sender: "seven@example.test", subject: "Seven", body: "Synthetic email in tab seven.",
  } }, sender);
  activeTabId = 7;
  assert.equal((await send({ type: "GET_ACTIVE_STATE" })).emailState.status, "suspicious");
  activeTabId = 8;
  assert.equal((await send({ type: "GET_ACTIVE_STATE" })).emailState, null,
    "A Gmail tab without a scan must not inherit another tab's verdict.");
  tabs.set(7, { id: 7, url: "https://mail.google.com/mail/u/0/#inbox" });
  activeTabId = 7;
  assert.equal((await send({ type: "GET_ACTIVE_STATE" })).emailState, null,
    "Returning to the inbox must not show an earlier message as the current scan.");
});

test("URL tab results expire and are isolated by configured API origin", async () => {
  const url = "https://ttl.example.test/";
  const sender = { tab: { id: 9 }, url };
  tabs.set(9, { id: 9, url });
  const before = requests.length;
  const realNow = Date.now;
  try {
    await send({ type: "PAGE_GUARD_SCAN", url }, sender);
    const currentTime = realNow();
    Date.now = () => currentTime + 301000;
    await send({ type: "PAGE_GUARD_SCAN", url }, sender);
    assert.equal(requests.length, before + 2, "Expired tab state must not bypass the five-minute cache TTL.");
    storedLocal.apiBase = "http://127.0.0.1:8000";
    await send({ type: "PAGE_GUARD_SCAN", url }, sender);
    assert.equal(requests.at(-1).url, "http://127.0.0.1:8000/api/v1/scan",
      "Switching API origin must not reuse a verdict from another backend.");
  } finally {
    Date.now = realNow;
    storedLocal.apiBase = "http://127.0.0.1:18000";
  }
});

test("revoking Gmail access stops content scripts and clears email state", async () => {
  storedLocal.autoEmailScan = true;
  const before = tabMessages.length;
  await listeners.permissionsRemoved({ origins: ["https://mail.google.com/*"] });
  assert.equal(storedLocal.autoEmailScan, false);
  assert.ok(tabMessages.slice(before).some(({ message }) => message.type === "DISABLE_GMAIL"),
    "Already injected Gmail scripts must stop observing message contents after permission revocation.");
  assert.equal([...session.keys()].some(key => key === "latestEmail" || key.startsWith("email:")), false);
});

test("URL cache cannot hide a changed model identity or missing metadata", async () => {
  const url = "https://identity.example.test/";
  const sender = {tab: {id: 10}, url};
  tabs.set(10, {id: 10, url});
  storedLocal.autoUrlScan = true;
  const before = requests.length;
  try {
    await send({type: "PAGE_GUARD_SCAN", url}, sender);
    await send({type: "PAGE_GUARD_SCAN", url}, sender);
    assert.equal(requests.length, before + 1);
    urlIdentity = "b".repeat(64);
    await send({type: "PAGE_GUARD_SCAN", url}, sender);
    assert.equal(requests.length, before + 2, "A new model must invalidate both tab and shared URL caches.");
    urlIdentity = null;
    await send({type: "PAGE_GUARD_SCAN", url}, sender);
    await send({type: "PAGE_GUARD_SCAN", url}, sender);
    assert.equal(requests.length, before + 4, "Unknown model identity cannot authorize cache reuse.");
  } finally { urlIdentity = "a".repeat(64); tabs.delete(10); }
});

test("cached auto URL results retain the current redaction disclosure", async () => {
  const plain = "https://redaction.example.test/";
  tabs.set(11, {id: 11, url: plain});
  storedLocal.autoUrlScan = true;
  const before = requests.length;
  await send({type: "PAGE_GUARD_SCAN", url: plain}, {tab: {id: 11}, url: plain});
  const url = plain + "?private=value";
  tabs.set(11, {id: 11, url});
  await send({type: "PAGE_GUARD_SCAN", url}, {tab: {id: 11}, url});
  assert.equal(requests.length, before + 1);
  assert.equal(session.get("tab:11").redacted, true);
  assert.equal(session.get("tab:11").url, plain);
  tabs.delete(11);
});

test("email deduplicates only in-flight requests and never hides model changes or failures", async () => {
  const priorFetch = globalThis.fetch;
  const priorEnabled = storedLocal.autoEmailScan;
  storedLocal.autoEmailScan = true;
  const sender = { tab: { id: 12 }, url: "https://mail.google.com/mail/u/0/#inbox/model-fixture" };
  const email = { sender: "fixture@example.test", subject: "Model fixture", body: "Synthetic message." };
  let calls = 0;
  let release;
  let fail = false;
  // Deliberately synthetic model versions and scores: these test transport only.
  let response = {
    scan_id: "fixture-v1", scan_type: "email", result_label: "safe", confidence_score: .11,
    risk_level: "low", model_version: "fixture:v1", analysis: { provider: "c3", zone: 0, has_header: false },
  };
  globalThis.fetch = async (url, options) => {
    calls++;
    assert.equal(url, "http://127.0.0.1:18000/api/check-email");
    assert.deepEqual(JSON.parse(options.body), email);
    if (fail) throw new TypeError("Synthetic offline failure");
    if (calls === 1) await new Promise(resolve => { release = resolve; });
    return { ok: true, json: async () => structuredClone(response) };
  };
  try {
    const pendingA = send({ type: "GMAIL_EMAIL_OPEN", email }, sender);
    const pendingB = send({ type: "GMAIL_EMAIL_OPEN", email }, sender);
    for (let i = 0; i < 100 && !release; i++) await delay(10);
    assert.equal(typeof release, "function");
    await delay(50);
    assert.equal(calls, 1, "Concurrent identical requests must share in-flight work.");
    release();
    const [first, duplicate] = await Promise.all([pendingA, pendingB]);
    assert.deepEqual(duplicate, first);
    assert.equal(first.result.confidence_score, .11);
    assert.equal(first.status, "safe");
    response = { ...response, model_version: "fixture:v2", confidence_score: .89,
      result_label: "malicious", risk_level: "high", analysis: { ...response.analysis, zone: 2 } };
    const next = await send({ type: "GMAIL_EMAIL_OPEN", email }, sender);
    assert.equal(calls, 2, "G4: reopening must reach the API even inside the former cache TTL.");
    assert.equal(next.result.model_version, "fixture:v2");
    assert.equal(next.result.confidence_score, .89);
    assert.equal(next.status, "malicious");
    assert.deepEqual(next.result.analysis, response.analysis);
    fail = true;
    const failed = await send({ type: "GMAIL_EMAIL_OPEN", email }, sender);
    assert.equal(calls, 3);
    assert.equal(failed.status, "error", "A previous successful result must not mask an upstream failure.");
  } finally {
    release?.();
    globalThis.fetch = priorFetch;
    storedLocal.autoEmailScan = priorEnabled;
  }
});
