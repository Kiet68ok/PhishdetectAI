(() => {
  const controllerKey = "__phishDetectGmailController";
  if (window[controllerKey]) return;

  const overlay = window.__phishDetectOverlayManager;
  if (!overlay) return;

  const MAX_BODY = 100000;
  const results = new Map();
  let timer;
  let observer;
  let activeMessageId = "";
  let activeKey = "";
  let sequence = 0;
  let stopped = false;
  let lastReadError = "";

  function openMessageId() {
    const parts = location.hash.slice(1).split("?")[0].split("/").filter(Boolean);
    const root = parts[0];
    if (!["inbox", "all", "sent", "imp", "trash", "spam", "starred", "drafts", "label", "search", "category", "snoozed", "scheduled"].includes(root)) return null;
    if (parts.length < (["label", "search", "category"].includes(root) ? 3 : 2)) return null;
    const account = location.pathname.match(/\/mail\/u\/(\d+)\//)?.[1] ?? "0";
    return `${account}:${parts.at(-1)}`;
  }

  function visible(element) {
    const rect = element.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0 && getComputedStyle(element).visibility !== "hidden";
  }

  function clearOverlay() {
    overlay.clear("email");
  }

  function showScanning() {
    overlay.showScanning("email", "Email đang mở trong Gmail", activeMessageId);
  }

  function showResult(state, subject) {
    const target = subject ? `Chủ đề: ${subject}` : "Email đang mở trong Gmail";
    overlay.showResult("email", state, target, activeMessageId);
  }

  function readOpenEmail() {
    const messageId = openMessageId();
    if (!messageId) return null;
    const bodies = [...document.querySelectorAll("div.a3s")]
      .filter(element => visible(element) && element.innerText.trim());
    const bodyNode = bodies.at(-1);
    if (!bodyNode) return { messageId, error: "Could not read the open email body. No data was sent." };

    const bodyClone = bodyNode.cloneNode(true);
    bodyClone.querySelectorAll("blockquote, .gmail_quote, .gmail_attr, script, style").forEach(node => node.remove());
    const body = bodyClone.innerText.trim();
    const subject = document.querySelector("h2.hP")?.innerText?.trim() ?? "";
    const senders = [...document.querySelectorAll(".gD[email]")].filter(visible);
    const sender = senders.at(-1)?.getAttribute("email")?.trim() ?? "";
    if (!body) return { messageId, error: "The open email has no readable message body. No data was sent." };
    if (body.length > MAX_BODY || subject.length > 998 || sender.length > 998) {
      return { messageId, error: "The open email exceeds the API scan size limits. No data was sent." };
    }
    return { messageId, email: { subject, body, sender } };
  }

  async function scanOpenMessage() {
    if (stopped) return;
    const open = readOpenEmail();
    if (!open) {
      ++sequence;
      activeMessageId = "";
      activeKey = "";
      lastReadError = "";
      clearOverlay();
      return;
    }
    if (open.messageId !== activeMessageId) {
      activeMessageId = open.messageId;
      activeKey = "";
      lastReadError = "";
    }
    if (open.error) {
      if (lastReadError !== open.messageId + open.error) {
        lastReadError = open.messageId + open.error;
        const state = { status: "error", message: open.error };
        chrome.runtime.sendMessage({ type: "GMAIL_READ_ERROR", message: open.error }).catch(() => undefined);
        showResult(state, "");
      }
      return;
    }
    lastReadError = "";
    const messageKey = open.messageId;
    if (messageKey === activeKey) return;
    const cached = results.get(messageKey);
    if (cached) {
      activeKey = messageKey;
      showResult(cached, open.email.subject);
      return;
    }

    activeKey = messageKey;
    const currentSequence = ++sequence;
    showScanning();
    try {
      const response = await chrome.runtime.sendMessage({
        type: "GMAIL_EMAIL_OPEN",
        email: open.email,
      });
      if (stopped || sequence !== currentSequence || activeMessageId !== open.messageId) return;
      const state = response && ["safe", "suspicious", "malicious", "unknown", "error"].includes(response.status)
        ? response : { status: "unknown", message: "The API returned no recognized result." };
      showResult(state, open.email.subject);
      if (state.status !== "error") results.set(messageKey, state);
    } catch {
      if (!stopped && sequence === currentSequence && activeMessageId === open.messageId) {
        showResult({
          status: "error",
          message: "Cannot reach the extension or PhishDetect API. This is not a safe result.",
        }, open.email.subject);
      }
    }
    while (results.size > 20) results.delete(results.keys().next().value);
  }

  function schedule() {
    const messageId = openMessageId();
    if (!messageId) {
      clearTimeout(timer);
      if (activeMessageId) {
        ++sequence;
        activeMessageId = "";
        activeKey = "";
        lastReadError = "";
        clearOverlay();
      }
      timer = setTimeout(scanOpenMessage, 80);
      return;
    }
    if (messageId !== activeMessageId) {
      activeMessageId = messageId;
      activeKey = "";
      ++sequence;
      showScanning();
    }
    clearTimeout(timer);
    timer = setTimeout(scanOpenMessage, 350);
  }

  function stop() {
    stopped = true;
    ++sequence;
    clearTimeout(timer);
    observer?.disconnect();
    window.removeEventListener("hashchange", schedule);
    window.removeEventListener("popstate", schedule);
    chrome.runtime.onMessage.removeListener(runtimeListener);
    clearOverlay();
    delete window[controllerKey];
  }

  const runtimeListener = message => {
    if (message?.type === "DISABLE_GMAIL") stop();
  };
  observer = new MutationObserver(schedule);
  observer.observe(document.documentElement, { childList: true, subtree: true });
  window.addEventListener("hashchange", schedule);
  window.addEventListener("popstate", schedule);
  chrome.runtime.onMessage.addListener(runtimeListener);
  window[controllerKey] = { stop };
  schedule();
})();
