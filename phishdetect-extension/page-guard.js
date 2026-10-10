(() => {
  const controllerKey = "__phishDetectPageGuard";
  if (window[controllerKey]) return;

  const overlay = window.__phishDetectOverlayManager;
  const supported = /^(https?):$/.test(location.protocol) && window.top === window;
  if (!supported || !overlay) return;

  let activeUrl = "";
  let enabled = false;
  let autoEmailEnabled = false;
  let stopped = false;
  let requestSequence = 0;
  let routeTimer;

  function isGmail(url) {
    try { return new URL(url).origin === "https://mail.google.com"; }
    catch { return false; }
  }

  function clear() {
    overlay.clear("url");
  }

  async function scan(url) {
    if (stopped || !enabled || !url) return;
    activeUrl = url;
    const sequence = ++requestSequence;
    if (isGmail(url)) {
      try {
        const config = await chrome.storage.local.get({ autoEmailScan: false });
        if (stopped || sequence !== requestSequence || activeUrl !== url) return;
        autoEmailEnabled = Boolean(config.autoEmailScan);
      } catch {
        overlay.showResult("url", {
          status: "unknown",
          message: "Could not read Auto Email Scan settings for Gmail.",
        }, url, url);
        return;
      }
    }
    if (isGmail(url) && autoEmailEnabled) {
      clear();
      return;
    }
    overlay.showScanning("url", url, url);
    try {
      const state = await chrome.runtime.sendMessage({ type: "PAGE_GUARD_SCAN", url });
      if (stopped || sequence !== requestSequence || activeUrl !== url) return;
      if (!state || !["safe", "suspicious", "malicious", "unknown", "error", "scanning", "bypassed", "suppressed"].includes(state.status)) {
        overlay.showResult("url", {
          status: "unknown",
          message: "The extension did not return a recognized scan state.",
        }, url, url);
        return;
      }
      if (state.status === "bypassed" || state.status === "suppressed") {
        clear();
        return;
      }
      overlay.showResult("url", state, state.url || url, url);
    } catch {
      if (!stopped && sequence === requestSequence && activeUrl === url) {
        overlay.showResult("url", {
          status: "error",
          message: "Cannot reach the extension background service. This is not a safe verdict.",
        }, url, url);
      }
    }
  }

  function routeChanged(url = location.href) {
    if (url === activeUrl) return;
    clearTimeout(routeTimer);
    routeTimer = setTimeout(() => { void scan(url); }, 180);
  }

  const hashListener = () => routeChanged();
  const popstateListener = () => routeChanged();
  const runtimeListener = message => {
    if (message?.type === "PAGE_GUARD_ROUTE" && typeof message.url === "string") routeChanged(message.url);
    if (message?.type === "DISABLE_URL_GUARD") stop();
  };

  function stop() {
    stopped = true;
    requestSequence++;
    clearTimeout(routeTimer);
    clear();
    chrome.runtime.onMessage.removeListener(runtimeListener);
    window.removeEventListener("hashchange", hashListener);
    window.removeEventListener("popstate", popstateListener);
    delete window[controllerKey];
  }

  chrome.runtime.onMessage.addListener(runtimeListener);
  window.addEventListener("hashchange", hashListener);
  window.addEventListener("popstate", popstateListener);
  window[controllerKey] = { scan: routeChanged, stop };

  void chrome.storage.local.get({ autoUrlScan: false, autoEmailScan: false }).then(config => {
    if (stopped) return;
    enabled = Boolean(config.autoUrlScan);
    autoEmailEnabled = Boolean(config.autoEmailScan);
    if (enabled) void scan(location.href);
  }).catch(() => {
    overlay.showResult("url", {
      status: "unknown",
      message: "Could not read Auto URL Scan settings.",
    }, location.href, location.href);
  });
})();
