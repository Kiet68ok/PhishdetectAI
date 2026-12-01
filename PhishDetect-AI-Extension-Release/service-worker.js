import {
  DEFAULT_API,
  apiPermissionOrigin,
  requestEmailScan,
  requestScan,
  requestUrlIdentity,
  sanitizeAutoUrl,
  sharedScanUrl,
  webBase,
} from "./lib.mjs";

const DEFAULTS = {
  apiBase: DEFAULT_API,
  webBase: DEFAULT_API,
  autoUrlScan: false,
  autoEmailScan: false,
};
const CACHE_TTL = 5 * 60 * 1000;
const URL_PERMISSION_ORIGINS = ["http://*/*", "https://*/*"];
const GMAIL_ORIGIN = "https://mail.google.com/*";
const URL_GUARD_SCRIPT_ID = "phishdetect-url-guard";
const AUTO_URL_PERMISSION = {
  permissions: ["tabs", "webNavigation", "scripting"],
  origins: URL_PERMISSION_ORIGINS,
};
const AUTO_EMAIL_PERMISSION = {
  permissions: ["scripting"],
  origins: [GMAIL_ORIGIN],
};
const tabJobs = new Map();
const emailJobs = new Map();
const tabTimers = new Map();
const urlResultCache = new Map();

const tabStateKey = tabId => `tab:${tabId}`;
const emailStateKey = tabId => `email:${tabId}`;

function readFreshCache(cache, key) {
  const entry = cache.get(key);
  if (!entry) return null;
  if (Date.now() - entry.savedAt > CACHE_TTL) {
    cache.delete(key);
    return null;
  }
  return entry.state;
}

function writeBoundedCache(cache, key, state) {
  cache.delete(key);
  cache.set(key, { state, savedAt: Date.now() });
  if (cache.size > 50) cache.delete(cache.keys().next().value);
}

async function settings() {
  const stored = await chrome.storage.local.get(DEFAULTS);
  // A previous development build may have saved localhost. Never let that
  // value redirect this public release away from the reviewed VPS.
  let api = DEFAULT_API;
  let web = DEFAULT_API;
  try { api = apiBase(stored.apiBase || DEFAULT_API); } catch { /* migrate below */ }
  try { web = webBase(stored.webBase || api); } catch { /* migrate below */ }
  const config = { ...DEFAULTS, ...stored, apiBase: api, webBase: web };
  const updates = {};
  if (stored.apiBase !== api) updates.apiBase = api;
  if (stored.webBase !== web) updates.webBase = web;
  if (Object.keys(updates).length) await chrome.storage.local.set(updates);
  return config;
}

async function digest(value) {
  const bytes = new TextEncoder().encode(value);
  const hash = await crypto.subtle.digest("SHA-256", bytes);
  return [...new Uint8Array(hash)].map(byte => byte.toString(16).padStart(2, "0")).join("");
}

function errorText(error, apiBase) {
  if (error?.name === "AbortError") return "The scan timed out. Check the API and model service.";
  if (error instanceof TypeError) {
    const endpoint = typeof apiBase === "string" ? ` at ${apiBase}` : "";
    return `Cannot reach the PhishDetect API${endpoint}. No safety conclusion was returned.`;
  }
  return error instanceof Error ? error.message : "The scan failed. Try again shortly.";
}

function labelFor(result) {
  if (typeof result?.result_label === "string") return result.result_label;
  return result?.is_phishing ? "phishing" : "safe";
}

function stateForResult(result, kind, url, redacted = false) {
  const label = labelFor(result);
  const dangerous = ["phishing", "malicious"].includes(label);
  return {
    status: dangerous ? "malicious" : label === "suspicious" ? "suspicious" : label === "safe" ? "safe" : "unknown",
    kind,
    url: kind === "url" ? url : undefined,
    redacted,
    result,
    updatedAt: Date.now(),
  };
}

async function setTabState(tabId, state) {
  await chrome.storage.session.set({ [tabStateKey(tabId)]: state });
  const label = state.result ? labelFor(state.result) : "";
  const badge = ["phishing", "malicious"].includes(label) ? "!" : label === "suspicious" ? "?" : "";
  await chrome.action.setBadgeText({ tabId, text: badge });
  if (badge) {
    await chrome.action.setBadgeBackgroundColor({
      tabId, color: badge === "!" ? "#c62828" : "#b7791f",
    });
  }
  await chrome.action.setTitle({
    tabId,
    title: badge ? `PhishDetect: ${label} — open popup for details` : "PhishDetect",
  });
}

async function storeEmailState(tabId, state) {
  await chrome.storage.session.set({ [emailStateKey(tabId)]: emailStateForStorage(state) });
}

async function clearEmailStates() {
  const stored = await chrome.storage.session.get(null);
  const keys = Object.keys(stored).filter(key => key === "latestEmail" || key.startsWith("email:"));
  if (keys.length) await chrome.storage.session.remove(keys);
}

async function incognitoAccessAllowed() {
  if (typeof chrome.extension?.isAllowedIncognitoAccess !== "function") return false;
  return new Promise((resolve, reject) => {
    let settled = false;
    const finish = value => {
      if (settled) return;
      settled = true;
      resolve(Boolean(value));
    };
    try {
      const response = chrome.extension.isAllowedIncognitoAccess(finish);
      if (response && typeof response.then === "function") response.then(finish, reject);
      else if (typeof response === "boolean") finish(response);
    } catch (error) {
      reject(error);
    }
  });
}

function emailStateForStorage(state) {
  if (!state?.result) return state;
  const result = { ...state.result };
  delete result.input_data;
  if (result.analysis && typeof result.analysis === "object") {
    const analysis = { ...result.analysis };
    delete analysis.explain;
    result.analysis = analysis;
  }
  return { ...state, result };
}

async function getTab(tabId) {
  try { return await chrome.tabs.get(tabId); }
  catch (error) {
    if (error instanceof Error && /No tab with id/i.test(error.message)) return null;
    throw error;
  }
}

async function urlPermissionGranted() {
  return chrome.permissions.contains({
    permissions: ["tabs", "webNavigation", "scripting"],
    origins: URL_PERMISSION_ORIGINS,
  });
}

async function urlGuardRegistered() {
  const scripts = await chrome.scripting.getRegisteredContentScripts({ ids: [URL_GUARD_SCRIPT_ID] });
  return scripts.length > 0;
}

async function injectUrlGuard(tabId) {
  try {
    await chrome.scripting.executeScript({ target: { tabId }, files: ["overlay-ui.js", "page-guard.js"] });
  } catch (error) {
    const state = {
      status: "unknown", kind: "url",
      message: `The PhishDetect notification could not start on this page: ${errorText(error)}`,
      updatedAt: Date.now(),
    };
    await chrome.storage.session.set({ [tabStateKey(tabId)]: state });
    await chrome.action.setBadgeText({ tabId, text: "" });
  }
}

async function enableUrlGuard() {
  if (!(await urlPermissionGranted())) {
    throw new Error("Grant HTTP/HTTPS site access and scripting permission to enable URL notifications.");
  }
  let registered = await chrome.scripting.getRegisteredContentScripts({ ids: [URL_GUARD_SCRIPT_ID] });
  if (registered.length && JSON.stringify(registered[0].js) !== JSON.stringify(["overlay-ui.js", "page-guard.js"])) {
    await chrome.scripting.unregisterContentScripts({ ids: [URL_GUARD_SCRIPT_ID] });
    registered = [];
  }
  if (!registered.length) {
    await chrome.scripting.registerContentScripts([{
      id: URL_GUARD_SCRIPT_ID,
      matches: URL_PERMISSION_ORIGINS,
      js: ["overlay-ui.js", "page-guard.js"],
      runAt: "document_start",
      allFrames: false,
      persistAcrossSessions: true,
    }]);
  }
  const tabs = await chrome.tabs.query({});
  await Promise.all(tabs.filter(tab => Number.isInteger(tab.id) && /^https?:/.test(tab.url || ""))
    .map(tab => injectUrlGuard(tab.id)));
}

async function disableUrlGuard() {
  const tabs = await chrome.tabs.query({});
  await Promise.all(tabs.filter(tab => Number.isInteger(tab.id)).map(tab =>
    chrome.tabs.sendMessage(tab.id, { type: "DISABLE_URL_GUARD" }).catch(() => undefined)
  ));
  if (await urlGuardRegistered()) await chrome.scripting.unregisterContentScripts({ ids: [URL_GUARD_SCRIPT_ID] });
}

async function supportedEmailPermission() {
  const granted = await chrome.permissions.contains({
    permissions: ["scripting"],
    origins: [GMAIL_ORIGIN],
  });
  return granted;
}

async function apiPermissionGranted(base) {
  return chrome.permissions.contains({ origins: [apiPermissionOrigin(base)] });
}

async function publishUrlState(tabId, current) {
  const latest = await chrome.storage.session.get(tabStateKey(tabId));
  if (latest[tabStateKey(tabId)]?.requestId !== current.requestId) return false;
  await setTabState(tabId, current.state);
  return true;
}

async function scanTabUrl(tabId, requestedUrl) {
  const config = await settings();
  if (!config.autoUrlScan) return { status: "unknown", kind: "url", message: "Automatic URL scanning is disabled." };

  const tab = await getTab(tabId);
  const rawUrl = requestedUrl ?? tab?.url;
  if (!rawUrl) return { status: "unknown", kind: "url", message: "The current tab URL is unavailable." };
  if (tab?.incognito && !(await incognitoAccessAllowed())) {
    return { status: "unknown", kind: "url", message: "Incognito scanning is unavailable unless you explicitly allow PhishDetect in Chrome's Incognito settings." };
  }
  if (config.autoEmailScan && /^https:\/\/mail\.google\.com\//i.test(rawUrl)) {
    const state = {
      status: "suppressed", kind: "url",
      message: "Auto Email Scan is active; Gmail is checked as an open email instead of a page URL.",
      updatedAt: Date.now(),
    };
    if (tab) await chrome.storage.session.set({ [tabStateKey(tabId)]: state });
    await chrome.action.setBadgeText({ tabId, text: "" });
    return state;
  }
  let sanitized;
  try { sanitized = sanitizeAutoUrl(rawUrl); }
  catch {
    const state = { status: "unknown", kind: "url", updatedAt: Date.now() };
    if (tab) await chrome.storage.session.set({ [tabStateKey(tabId)]: state });
    await chrome.action.setBadgeText({ tabId, text: "" });
    return state;
  }

  if (sanitized.skipped) {
    const state = { status: "unknown", kind: "url", message: sanitized.reason, updatedAt: Date.now() };
    if (tab) await chrome.storage.session.set({ [tabStateKey(tabId)]: state });
    await chrome.action.setBadgeText({ tabId, text: "" });
    return state;
  }

  if (!(await urlPermissionGranted())) {
    const state = { status: "unknown", kind: "url",
      message: "Grant site access to enable automatic URL scanning.", updatedAt: Date.now() };
    if (tab) await chrome.storage.session.set({ [tabStateKey(tabId)]: state });
    await chrome.action.setBadgeText({ tabId, text: "" });
    return state;
  }

  const urlHash = await digest(sanitized.url);
  const key = tabStateKey(tabId);
  const bypassKey = `urlBypass:${urlHash}`;
  const bypassState = await chrome.storage.session.get(bypassKey);
  if (bypassState[bypassKey]?.expiresAt > Date.now()) {
    await chrome.storage.session.remove(bypassKey);
    return { status: "bypassed", kind: "url", url: sanitized.url, updatedAt: Date.now() };
  }
  if (bypassState[bypassKey]) await chrome.storage.session.remove(bypassKey);

  const identity = await requestUrlIdentity(config.apiBase);
  const latestConfig = await settings();
  const latestTab = await getTab(tabId);
  if (!latestConfig.autoUrlScan || latestConfig.apiBase !== config.apiBase || latestTab?.url !== rawUrl) {
    return { status: "unknown", kind: "url", message: "The tab or scanning settings changed. No result was reused." };
  }
  const cacheKey = `${config.apiBase}|${urlHash}|${identity ?? "unverified"}`;
  const prior = await chrome.storage.session.get(key);
  if (identity && prior[key]?.cacheKey === cacheKey && Date.now() - prior[key].updatedAt <= CACHE_TTL &&
      prior[key]?.result?.details?.inference_fingerprint === identity &&
      ["safe", "suspicious", "malicious"].includes(prior[key]?.status)) {
    const reused = { ...prior[key], redacted: sanitized.redacted };
    await setTabState(tabId, reused);
    return reused;
  }

  const current = tabJobs.get(tabId);
  if (current?.cacheKey === cacheKey) return current.promise;
  current?.controller.abort();
  const cached = identity ? readFreshCache(urlResultCache, cacheKey) : null;
  if (cached) {
    const state = {
      ...cached,
      url: sanitized.url,
      redacted: sanitized.redacted,
      urlHash, cacheKey,
    };
    if (tab) {
      await chrome.storage.session.set({ [key]: state });
      await setTabState(tabId, state);
    }
    return state;
  }

  const requestId = crypto.randomUUID();
  const controller = new AbortController();
  const state = {
    status: "scanning", kind: "url", url: sanitized.url, redacted: sanitized.redacted,
    urlHash, cacheKey, requestId, updatedAt: Date.now(),
  };
  let job;
  const promise = (async () => {
    await chrome.storage.session.set({ [key]: state });
    await chrome.action.setBadgeText({ tabId, text: "…" });
    const timeout = setTimeout(() => controller.abort(), 90000);
    try {
      const result = await requestScan(config.apiBase, sanitized.url, controller.signal);
      const complete = {
        ...stateForResult(result, "url", sanitized.url, sanitized.redacted),
        urlHash, cacheKey, requestId,
      };
      const written = await publishUrlState(tabId, { requestId, state: complete });
      if (written && identity && result.details.inference_fingerprint === identity) writeBoundedCache(urlResultCache, cacheKey, complete);
      return complete;
    } catch (error) {
      const failed = {
        status: "error", kind: "url", url: sanitized.url, redacted: sanitized.redacted,
        urlHash, cacheKey, requestId, message: errorText(error, config.apiBase), updatedAt: Date.now(),
      };
      if (await publishUrlState(tabId, { requestId, state: failed })) {
        await chrome.action.setBadgeText({ tabId, text: "!" });
        await chrome.action.setBadgeBackgroundColor({ tabId, color: "#52627a" });
      }
      return failed;
    } finally {
      clearTimeout(timeout);
      if (tabJobs.get(tabId)?.requestId === requestId) tabJobs.delete(tabId);
    }
  })();
  job = { urlHash, cacheKey, requestId, controller, promise };
  tabJobs.set(tabId, job);
  return promise;
}

function scheduleUrlScan(tabId) {
  const old = tabTimers.get(tabId);
  if (old) clearTimeout(old);
  tabTimers.set(tabId, setTimeout(() => {
    tabTimers.delete(tabId);
    scanTabUrl(tabId);
  }, 450));
}

async function injectGmail(tabId) {
  const config = await settings();
  if (!config.autoEmailScan || !(await supportedEmailPermission())) {
    return { ok: false, message: "Gmail scanning is disabled or its permission is missing." };
  }
  const tab = await getTab(tabId);
  if (!tab?.url?.startsWith("https://mail.google.com/")) {
    return { ok: false, message: "The Gmail tab is no longer available." };
  }
  if (tab.incognito && !(await incognitoAccessAllowed())) {
    return { ok: false, message: "Gmail scanning is unavailable in Incognito unless extension access is explicitly enabled." };
  }
  try {
    await chrome.scripting.executeScript({ target: { tabId }, files: ["overlay-ui.js", "gmail-content.js"] });
    return { ok: true };
  } catch (error) {
    const message = errorText(error, config.apiBase);
    await storeEmailState(tabId, {
      status: "error", kind: "email", message, routeHash: await digest(tab.url),
      apiBase: config.apiBase, updatedAt: Date.now(),
    });
    return { ok: false, message };
  }
}

async function runEmailScan(message, sender) {
  const config = await settings();
  if (!config.autoEmailScan || !(await supportedEmailPermission())) {
    return { status: "unknown", message: "Automatic Gmail scanning is disabled or permission was removed." };
  }
  if (!(await apiPermissionGranted(config.apiBase))) {
    return { status: "error", message: "PhishDetect does not have permission to connect to the production API. Reload the extension and check its site access." };
  }
  const tabId = sender.tab?.id;
  if (!Number.isInteger(tabId) || !sender.url?.startsWith("https://mail.google.com/")) {
    return { status: "unknown", message: "Email scanning is limited to Gmail Web." };
  }
  if (sender.tab.incognito && !(await incognitoAccessAllowed())) {
    return { status: "unknown", message: "Incognito email scanning is unavailable unless you explicitly allow PhishDetect in Chrome's Incognito settings." };
  }
  const email = message.email;
  if (!email || typeof email.subject !== "string" || typeof email.body !== "string" ||
      typeof email.sender !== "string") {
    return { status: "error", message: "Could not read the open email. No data was sent." };
  }
  const routeHash = await digest(sender.url);
  const fingerprint = await digest(JSON.stringify([config.apiBase, email.sender, email.subject, email.body]));
  const current = emailJobs.get(tabId);
  if (current?.fingerprint === fingerprint && current.routeHash === routeHash) return current.promise;
  current?.controller.abort();
  emailJobs.delete(tabId);
  // The email API has no pre-scan artifact identity to validate cached results.
  // Share only an in-flight request; every later request must reach the API.

  const requestId = crypto.randomUUID();
  const controller = new AbortController();
  const state = { status: "scanning", kind: "email", requestId, routeHash, apiBase: config.apiBase, updatedAt: Date.now() };
  const stateWrite = storeEmailState(tabId, state);
  const job = (async () => {
    const timeout = setTimeout(() => controller.abort(), 90000);
    try {
      await stateWrite;
      const result = await requestEmailScan(config.apiBase, email, controller.signal);
      const resultForUi = { ...result };
      delete resultForUi.input_data;
      const complete = { ...stateForResult(resultForUi, "email"), requestId, routeHash, apiBase: config.apiBase };
      if (emailJobs.get(tabId)?.requestId === requestId) {
        await storeEmailState(tabId, complete);
      }
      return complete;
    } catch (error) {
      const failed = { ...state, status: "error", message: errorText(error, config.apiBase), updatedAt: Date.now() };
      if (emailJobs.get(tabId)?.requestId === requestId) await storeEmailState(tabId, failed);
      return failed;
    } finally {
      clearTimeout(timeout);
      if (emailJobs.get(tabId)?.requestId === requestId) emailJobs.delete(tabId);
    }
  })();
  emailJobs.set(tabId, { fingerprint, routeHash, requestId, controller, promise: job });
  return job;
}

async function handleMessage(message, sender) {
  if (message?.type === "OPEN_SHARED_SCAN") {
    if (!Number.isInteger(sender.tab?.id) ||
        !(sender.url?.startsWith("http://") || sender.url?.startsWith("https://"))) {
      return { ok: false, message: "Shared scan details can only be opened from a supported web page." };
    }
    try {
      const config = await settings();
      const origin = webBase(config.webBase || config.apiBase);
      const url = sharedScanUrl(origin, message.token);
      await chrome.tabs.create({ url });
      return { ok: true };
    } catch (error) {
      return { ok: false, message: errorText(error) };
    }
  }
  if (message?.type === "GET_ACTIVE_STATE") {
    const config = await settings();
    const [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
    const stored = tab?.id ? await chrome.storage.session.get(tabStateKey(tab.id)) : {};
    const state = tab?.id ? await chrome.storage.session.get(emailStateKey(tab.id)) : {};
    const emailState = state[emailStateKey(tab?.id)];
    const emailMatches = Boolean(config.autoEmailScan && emailState && tab?.url &&
      emailState.apiBase === config.apiBase && emailState.routeHash === await digest(tab.url) &&
      Date.now() - emailState.updatedAt <= CACHE_TTL);
    const protection = await chrome.storage.session.get("protectionError");
    const permissionNotice = await chrome.storage.local.get("permissionCleanupError");
    return {
      settings: config,
      tab: tab ? { id: tab.id, url: tab.url ?? "" } : null,
      urlState: tab?.id ? stored[tabStateKey(tab.id)] ?? null : null,
      emailState: emailMatches ? emailState : null,
      protectionError: protection.protectionError ?? null,
      permissionCleanupError: permissionNotice.permissionCleanupError ?? null,
    };
  }
  if (message?.type === "AUTO_URL_ENABLED") {
    await enableUrlGuard();
    await chrome.storage.session.remove("protectionError");
    const [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
    if (tab?.id) scheduleUrlScan(tab.id);
    return { ok: true };
  }
  if (message?.type === "AUTO_URL_DISABLED") {
    for (const pending of tabJobs.values()) pending.controller.abort();
    tabJobs.clear();
    const tabs = await chrome.tabs.query({});
    await Promise.all(tabs.filter(tab => Number.isInteger(tab.id)).map(async tab => {
      await chrome.storage.session.remove(tabStateKey(tab.id));
      await chrome.action.setBadgeText({ tabId: tab.id, text: "" });
    }));
    await disableUrlGuard();
    const config = await settings();
    const permissionToRemove = { permissions: ["tabs", "webNavigation"], origins: URL_PERMISSION_ORIGINS };
    if (!config.autoEmailScan) {
      permissionToRemove.permissions.push("scripting");
    }
    await chrome.permissions.remove(permissionToRemove);
    return { ok: true };
  }
  if (message?.type === "AUTO_EMAIL_ENABLED") {
    const config = await settings();
    if (!config.autoEmailScan || !(await supportedEmailPermission())) {
      return { status: "error", message: "Gmail scanning is disabled or its permission is missing." };
    }
    if (!(await apiPermissionGranted(config.apiBase))) {
      return { status: "error", message: "PhishDetect does not have permission to connect to the production API. Reload the extension and check its site access." };
    }
    const tabs = await chrome.tabs.query({ url: "https://mail.google.com/*" });
    const results = await Promise.all(tabs.filter(tab => Number.isInteger(tab.id))
      .map(tab => injectGmail(tab.id)));
    const failed = results.find(result => !result.ok);
    if (failed) return { status: "error", message: failed.message };
    return { ok: true, gmailTabs: results.length };
  }
  if (message?.type === "AUTO_EMAIL_DISABLED") {
    for (const pending of emailJobs.values()) pending.controller.abort();
    emailJobs.clear();
    const tabs = await chrome.tabs.query({ url: "https://mail.google.com/*" });
    await Promise.all(tabs.filter(tab => Number.isInteger(tab.id)).map(tab =>
      chrome.tabs.sendMessage(tab.id, { type: "DISABLE_GMAIL" }).catch(() => undefined)
    ));
    await clearEmailStates();
    const config = await settings();
    const permissionToRemove = { origins: [GMAIL_ORIGIN] };
    if (!config.autoUrlScan) {
      permissionToRemove.permissions = ["scripting"];
    }
    await chrome.permissions.remove(permissionToRemove);
    return { ok: true };
  }
  if (message?.type === "PAGE_GUARD_SCAN") {
    const tabId = sender.tab?.id;
    if (!Number.isInteger(tabId) || typeof sender.url !== "string" ||
        !/^https?:/.test(sender.url) || message.url !== sender.url) {
      return { status: "unknown", kind: "url", message: "URL protection is only available on supported web pages." };
    }
    return scanTabUrl(tabId, sender.url);
  }
  if (message?.type === "PAGE_GUARD_CONTINUE") {
    const tabId = sender.tab?.id;
    if (!Number.isInteger(tabId) || typeof sender.url !== "string" ||
        !/^https?:/.test(sender.url) || message.url !== sender.url) {
      return { ok: false, message: "Could not validate the current page for a one-time bypass." };
    }
    const config = await settings();
    if (!config.autoUrlScan) return { ok: false, message: "Automatic URL protection is disabled." };
    const sanitized = sanitizeAutoUrl(sender.url);
    if (sanitized.skipped || !sanitized.url) {
      return { ok: false, message: sanitized.reason || "This URL cannot be bypassed." };
    }
    const urlHash = await digest(sanitized.url);
    const bypassKey = `urlBypass:${urlHash}`;
    const all = await chrome.storage.session.get(null);
    const expired = Object.entries(all)
      .filter(([key, value]) => key.startsWith("urlBypass:") && value?.expiresAt <= Date.now())
      .map(([key]) => key);
    if (expired.length) await chrome.storage.session.remove(expired);
    await chrome.storage.session.set({ [bypassKey]: { expiresAt: Date.now() + 60_000 } });
    return { ok: true };
  }
  if (message?.type === "GMAIL_EMAIL_OPEN") return runEmailScan(message, sender);
  if (message?.type === "GMAIL_READ_ERROR") {
    const tabId = sender.tab?.id;
    if (!Number.isInteger(tabId) || !sender.url?.startsWith("https://mail.google.com/")) {
      return { status: "unknown", message: "Email scanning is limited to Gmail Web." };
    }
    const config = await settings();
    if (!config.autoEmailScan) return { status: "unknown", message: "Automatic Gmail scanning is disabled." };
    emailJobs.get(tabId)?.controller.abort();
    emailJobs.delete(tabId);
    const state = {
      status: "error", kind: "email",
      message: typeof message.message === "string" ? message.message : "Could not read the open email. No data was sent.",
      routeHash: await digest(sender.url), apiBase: config.apiBase, updatedAt: Date.now(),
    };
    await storeEmailState(tabId, state);
    return state;
  }
  return { ok: false, message: "Unsupported extension request." };
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  handleMessage(message, sender).then(sendResponse).catch(error => {
    sendResponse({ status: "error", message: errorText(error) });
  });
  return true;
});

chrome.tabs.onActivated.addListener(({ tabId }) => {
  settings().then(config => {
    if (config.autoUrlScan) injectUrlGuard(tabId);
  });
  scheduleUrlScan(tabId);
  injectGmail(tabId);
});

chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  if (changeInfo.url || changeInfo.status === "complete") {
    scheduleUrlScan(tabId);
    if (tab.url?.startsWith("https://mail.google.com/")) injectGmail(tabId);
  }
});

chrome.tabs.onRemoved.addListener(tabId => {
  const pending = tabJobs.get(tabId);
  pending?.controller.abort();
  tabJobs.delete(tabId);
  emailJobs.get(tabId)?.controller.abort();
  emailJobs.delete(tabId);
  const timer = tabTimers.get(tabId);
  if (timer) clearTimeout(timer);
  tabTimers.delete(tabId);
  chrome.storage.session.remove([tabStateKey(tabId), emailStateKey(tabId)]);
});

function handleNavigation(details) {
  if (details.frameId !== 0) return;
  scheduleUrlScan(details.tabId);
  chrome.tabs.sendMessage(details.tabId, { type: "PAGE_GUARD_ROUTE", url: details.url }).catch(() => undefined);
  if (details.url.startsWith("https://mail.google.com/")) injectGmail(details.tabId);
}

// webNavigation là quyền tùy chọn: chưa được cấp thì chrome.webNavigation là undefined,
// và gọi .onCommitted ở cấp cao nhất sẽ làm cả service worker lỗi ngay khi khởi động.
let navigationListenersRegistered = false;
function registerNavigationListeners() {
  if (navigationListenersRegistered || !chrome.webNavigation) return;
  navigationListenersRegistered = true;
  chrome.webNavigation.onCommitted.addListener(handleNavigation);
  chrome.webNavigation.onHistoryStateUpdated.addListener(handleNavigation);
  chrome.webNavigation.onReferenceFragmentUpdated.addListener(handleNavigation);
}
registerNavigationListeners();
chrome.permissions.onAdded.addListener(registerNavigationListeners);

chrome.permissions.onRemoved.addListener(async removed => {
  const config = await settings();
  const updates = {};
  if (removed.permissions?.some(permission => ["tabs", "webNavigation", "scripting"].includes(permission)) ||
      removed.origins?.some(origin => URL_PERMISSION_ORIGINS.includes(origin))) {
    updates.autoUrlScan = false;
  }
  if (removed.permissions?.includes("scripting") || removed.origins?.includes(GMAIL_ORIGIN)) {
    updates.autoEmailScan = false;
  }
  if (Object.keys(updates).length) await chrome.storage.local.set(updates);
  if (updates.autoEmailScan === false) {
    for (const pending of emailJobs.values()) pending.controller.abort();
    emailJobs.clear();
    await clearEmailStates();
  }
  if (updates.autoUrlScan === false && config.autoUrlScan &&
      !removed.permissions?.includes("scripting")) {
    for (const pending of tabJobs.values()) pending.controller.abort();
    tabJobs.clear();
    await disableUrlGuard();
  }
  if (config.autoEmailScan && updates.autoEmailScan === false) {
    // Revoking host access can hide tab URLs; already injected scripts still
    // need an explicit stop message, so do not filter the query by URL.
    const tabs = await chrome.tabs.query({});
    await Promise.all(tabs.filter(tab => Number.isInteger(tab.id)).map(tab =>
      chrome.tabs.sendMessage(tab.id, { type: "DISABLE_GMAIL" }).catch(() => undefined)
    ));
  }
});

async function scanOpenTabs() {
  const config = await settings();
  if (!config.autoUrlScan && !config.autoEmailScan) return;
  if (config.autoUrlScan) {
    try { await enableUrlGuard(); }
    catch (error) {
      await chrome.storage.local.set({ autoUrlScan: false });
      await chrome.storage.session.set({
        protectionError: {
          kind: "url", status: "error",
          message: error instanceof Error ? error.message : errorText(error),
          updatedAt: Date.now(),
        },
      });
    }
  }
  const tabs = await chrome.tabs.query({ active: true });
  for (const tab of tabs) {
    if (!Number.isInteger(tab.id)) continue;
    if (config.autoUrlScan) scheduleUrlScan(tab.id);
    if (tab.url?.startsWith("https://mail.google.com/")) injectGmail(tab.id);
  }
}

chrome.runtime.onInstalled.addListener(async () => {
  // Previous extension versions stored a global email result without tab/route
  // ownership. It cannot safely identify the current message after upgrade.
  await clearEmailStates();
  await scanOpenTabs();
});
chrome.runtime.onStartup.addListener(scanOpenTabs);
