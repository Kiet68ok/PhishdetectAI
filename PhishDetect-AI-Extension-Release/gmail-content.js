(() => {
  const controllerKey = "__phishDetectGmailController";
  if (window[controllerKey]) return;

  const overlay = window.__phishDetectOverlayManager;
  if (!overlay) return;

  const MAX_BODY = 100000;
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

  // Exact payload equality avoids hash collisions. Keep only the current snapshot
  // in memory; never persist or log message contents.
  function messageKey(open) {
    return JSON.stringify([open.messageId, open.email.sender, open.email.subject, open.email.body]);
  }

  function isCurrentResponse(requestSequence, key) {
    if (stopped || sequence !== requestSequence || activeKey !== key) return false;
    // Gmail can mutate during the debounce window, before the next scan starts.
    const open = readOpenEmail();
    return Boolean(open && !open.error && messageKey(open) === key);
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

  function bodyWithLinks(bodyNode, plainText) {
    // Rebuild only readable text, layout tags and HTTP(S) anchors. Do not send
    // Gmail markup, tracking images, event handlers, styles or invented headers.
    let links = 0;
    const escape = text => text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
    function read(node) {
      if (node.nodeType === Node.TEXT_NODE) return escape(node.textContent ?? "");
      if (node.nodeType !== Node.ELEMENT_NODE) return "";
      if (node.matches("blockquote, .gmail_quote, .gmail_attr, script, style, iframe, object, template, noscript, input, button")) return "";
      const style = getComputedStyle(node);
      if (node.hidden || style.display === "none" || style.visibility === "hidden") return "";
      const content = [...node.childNodes].map(read).join("");
      if (node.tagName === "A") {
        const href = node.getAttribute("href") ?? "";
        if (/^https?:\/\//i.test(href)) {
          links++;
          return `<a href="${escape(href)}">${content}</a>`;
        }
      }
      const tag = node.tagName.toLowerCase();
      if (tag === "br") return "<br>";
      return /^(div|p|ul|ol|li|table|tr|td|th|h[1-6])$/.test(tag) ? `<${tag}>${content}</${tag}>` : content;
    }
    const html = read(bodyNode);
    return links ? `<div>${html}</div>` : plainText;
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
    const plainText = bodyClone.innerText.trim();
    const body = bodyWithLinks(bodyNode, plainText);
    const subject = document.querySelector("h2.hP")?.innerText?.trim() ?? "";
    const senders = [...document.querySelectorAll(".gD[email]")].filter(visible);
    const sender = senders.at(-1)?.getAttribute("email")?.trim() ?? "";
    if (!plainText) return { messageId, error: "The open email has no readable message body. No data was sent." };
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
      if (activeKey) {
        ++sequence;
        activeKey = "";
      }
      if (lastReadError !== open.messageId + open.error) {
        lastReadError = open.messageId + open.error;
        const state = { status: "error", message: open.error };
        chrome.runtime.sendMessage({ type: "GMAIL_READ_ERROR", message: open.error }).catch(() => undefined);
        showResult(state, "");
      }
      return;
    }
    lastReadError = "";
    const key = messageKey(open);
    if (key === activeKey) return;
    // Deduplicate unchanged open content, not completed results across opens.
    // Without a verifiable model identity, reopening must request a fresh scan.
    activeKey = key;
    const currentSequence = ++sequence;
    showScanning();
    try {
      const response = await chrome.runtime.sendMessage({
        type: "GMAIL_EMAIL_OPEN",
        email: open.email,
      });
      if (!isCurrentResponse(currentSequence, key)) return;
      const state = response && ["safe", "suspicious", "malicious", "unknown", "error"].includes(response.status)
        ? response : { status: "unknown", message: "The API returned no recognized result." };
      showResult(state, open.email.subject);
    } catch {
      if (isCurrentResponse(currentSequence, key)) {
        showResult({
          status: "error",
          message: "Cannot reach the extension or PhishDetect API. This is not a safe result.",
        }, open.email.subject);
      }
    }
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
    activeKey = "";
    activeMessageId = "";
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
  observer.observe(document.documentElement, { childList: true, subtree: true, characterData: true,
    attributes: true, attributeFilter: ["href", "email"] });
  window.addEventListener("hashchange", schedule);
  window.addEventListener("popstate", schedule);
  chrome.runtime.onMessage.addListener(runtimeListener);
  window[controllerKey] = { stop };
  schedule();
})();
