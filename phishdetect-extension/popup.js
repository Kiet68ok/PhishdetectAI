import {
  DEFAULT_API,
  apiBase,
  apiPermissionOrigin,
  scanUrl,
  requestScan,
  displayScore,
  sharedScanUrl,
  webBase,
} from "./lib.mjs";

const el = id => document.getElementById(id);
const scanButton = el("scan");
const AUTO_URL_PERMISSION = { permissions: ["tabs", "webNavigation", "scripting"], origins: ["http://*/*", "https://*/*"] };
const AUTO_EMAIL_PERMISSION = { permissions: ["scripting"], origins: ["https://mail.google.com/*"] };
const PERMISSION_TIMEOUT = 20000;
let base = DEFAULT_API;
let web = DEFAULT_API;
let busy = false;

function vietnameseMessage(message) {
  if (typeof message !== "string") return "Đã xảy ra lỗi. Vui lòng thử lại.";
  if (/local extension supports/i.test(message)) return "Bản extension này chỉ hỗ trợ API cục bộ tại localhost hoặc 127.0.0.1.";
  if (/website address must be a local/i.test(message)) return "Địa chỉ website phải dùng localhost hoặc 127.0.0.1.";
  if (/enter a local API address/i.test(message)) return "Nhập địa chỉ API cục bộ, ví dụ http://127.0.0.1:18000.";
  if (/complete URL starting with http/i.test(message)) return "Nhập URL đầy đủ bắt đầu bằng http:// hoặc https://.";
  if (/use an HTTP or HTTPS URL/i.test(message)) return "Chỉ hỗ trợ URL HTTP/HTTPS tối đa 2.048 ký tự và không chứa thông tin đăng nhập.";
  if (/email is too large|email exceeds the scan size/i.test(message)) return "Email vượt quá giới hạn dung lượng cho phép.";
  if (/submitted data is not valid|not valid/i.test(message)) return "Dữ liệu gửi lên không hợp lệ.";
  if (/requires a valid sign-in/i.test(message)) return "API yêu cầu đăng nhập hợp lệ; extension không gửi token tài khoản.";
  if (/did not grant permission to connect to the PhishDetect API/i.test(message)) return "Chrome chưa cấp quyền kết nối API. Hãy cho phép truy cập localhost trong hộp thoại của Chrome.";
  if (/HTTP \d+/i.test(message)) return message.replace(/The scan failed/i, "Lượt quét thất bại");
  if (/unexpected result|inconsistent verdicts|different URL/i.test(message)) return "API trả về kết quả không hợp lệ hoặc không nhất quán. Vui lòng thử quét lại.";
  const unreachable = message.match(/Cannot reach the PhishDetect API at (https?:\/\/(?:127\.0\.0\.1|localhost)(?::\d+)?)/i);
  if (unreachable) return `Không thể kết nối tới API ${unreachable[1]}. Hãy kiểm tra backend và địa chỉ API trong Cài đặt kết nối.`;
  if (/cannot reach the local API|cannot reach the PhishDetect API|failed to fetch/i.test(message)) return "Không thể kết nối PhishDetect API. Hãy kiểm tra backend và địa chỉ API trong Cài đặt kết nối.";
  if (/scan timed out|timed out/i.test(message)) return "Quét quá thời gian chờ. Hãy kiểm tra API và dịch vụ mô hình.";
  if (/too many scans|wait a minute/i.test(message)) return "Đã vượt giới hạn lượt quét. Vui lòng đợi rồi thử lại.";
  if (/scanning service is not ready/i.test(message)) return "Dịch vụ quét chưa sẵn sàng. Hãy kiểm tra backend và mô hình.";
  if (/did not finish the .*permission prompt/i.test(message)) return "Chrome chưa hoàn tất yêu cầu cấp quyền. Hãy chấp nhận hộp thoại quyền của trình duyệt rồi thử lại.";
  if (/permission was not granted/i.test(message)) return "Chrome chưa cấp quyền cần thiết. Tính năng quét vẫn đang tắt.";
  if (/could not finish.*permission|could not update.*scan|permission was removed/i.test(message)) return "Không thể cập nhật quyền quét. Hãy kiểm tra quyền của PhishDetect trong Chrome.";
  if (/could not read the open email|no data was sent/i.test(message)) return "Không đọc được nội dung email đang mở. Không có dữ liệu nào được gửi.";
  if (/cannot access contents of the page|cannot access contents/i.test(message)) return "Chrome không cho phép PhishDetect truy cập tab Gmail. Hãy kiểm tra quyền Gmail của extension rồi tải lại trang Gmail.";
  if (/does not have permission to connect to the local API/i.test(message)) return "Chrome chưa cấp quyền kết nối API cục bộ. Mở Cài đặt kết nối và bấm Kiểm tra kết nối API để cấp quyền.";
  return message;
}

function showError(message) {
  el("error").textContent = vietnameseMessage(message);
  el("error").hidden = false;
}
function clearError() { el("error").textContent = ""; el("error").hidden = true; }
async function requestPermission(permission, feature, lateCleanup = permission) {
  if (await chrome.permissions.contains(permission)) return true;
  const request = chrome.permissions.request(permission);
  let timedOut = false;
  request.then(async granted => {
    if (!timedOut || !granted) return;
    try {
      const cleanup = typeof lateCleanup === "function" ? await lateCleanup() : lateCleanup;
      const removed = await chrome.permissions.remove(cleanup);
      if (!removed) throw new Error("Chrome did not remove the late permission grant.");
    } catch (error) {
      await chrome.storage.local.set({
        permissionCleanupError: `A late ${feature} permission grant could not be removed. Review PhishDetect permissions in Chrome.`,
      }).catch(storageError => console.error("Could not record permission cleanup failure.", storageError));
      console.error(`Could not remove late ${feature} permission grant.`, error);
    }
  }, () => {});
  return new Promise((resolve, reject) => {
    const timeout = setTimeout(() => {
      timedOut = true;
      reject(new Error(`Chrome did not finish the ${feature} permission prompt in time. Check for a browser prompt, then try again.`));
    }, PERMISSION_TIMEOUT);
    request.then(value => {
      clearTimeout(timeout);
      resolve(value);
    }, error => {
      clearTimeout(timeout);
      reject(error instanceof Error ? error : new Error(`Chrome could not grant the ${feature} permission.`));
    });
  });
}

function sendRuntimeMessage(message, timeoutMs = 15000) {
  let timeout;
  return Promise.race([
    chrome.runtime.sendMessage(message),
    new Promise((_, reject) => {
      timeout = setTimeout(() => reject(new Error("The extension service worker did not respond in time.")), timeoutMs);
    }),
  ]).finally(() => clearTimeout(timeout));
}

async function ensureApiPermission() {
  const permission = { origins: [apiPermissionOrigin(el("api").value)] };
  if (await chrome.permissions.contains(permission)) return true;
  return requestPermission(permission, "PhishDetect API");
}

function fact(label, value) {
  const dt = document.createElement("dt");
  const dd = document.createElement("dd");
  dt.textContent = label;
  dd.textContent = String(value);
  el("facts").append(dt, dd);
}

function urlFeatureName(raw, labels) {
  const aggregationNames = { max: "Cao nhất", mean: "Trung bình", min: "Thấp nhất" };
  const aggregate = raw.match(/^u_(.+)_(max|mean|min)$/);
  if (aggregate) {
    const label = labels[aggregate[1]] ?? aggregate[1].replaceAll("_", " ");
    return `${label} (${aggregationNames[aggregate[2]]})`;
  }
  const name = raw.startsWith("u_any_") ? raw.slice(6) : raw;
  const label = labels[name] ?? name.replaceAll("_", " ");
  return label.charAt(0).toLocaleUpperCase("vi-VN") + label.slice(1);
}

function renderExplanation(details, email = false) {
  const labels = {
    URL: "Tín hiệu URL",
    Header: "Người gửi và tiêu đề",
    Text: "Văn bản email",
    BodyStructure: "Cấu trúc nội dung",
    len: "Độ dài địa chỉ",
    host_len: "Độ dài tên miền",
    path_len: "Độ dài đường dẫn và truy vấn",
    n_dot: "Số dấu chấm trong địa chỉ",
    n_dash: "Số dấu gạch nối trong địa chỉ",
    n_at: "Số ký tự @",
    n_q: "Số dấu hỏi",
    n_eq: "Số dấu bằng",
    n_pct: "Số dấu phần trăm",
    n_amp: "Số dấu &",
    digit_ratio: "Tỷ lệ ký tự số",
    domain_entropy: "Độ hỗn loạn ký tự tên miền",
    host_entropy: "Độ hỗn loạn ký tự máy chủ",
    path_entropy: "Độ hỗn loạn ký tự đường dẫn",
    url_length: "Độ dài URL",
    n_subdomain: "Số tên miền phụ",
    has_port: "Có cổng chỉ định",
    is_ip: "Dùng địa chỉ IP làm tên máy chủ",
    has_https: "Có HTTPS trong địa chỉ",
    is_https: "Có HTTPS trong địa chỉ",
    risky_tld: "Hậu tố tên miền có rủi ro",
    punycode: "Tên miền dùng Punycode",
    shortener: "Dịch vụ rút gọn URL",
    dslash_path: "Đường dẫn có hai dấu gạch chéo",
    nested_enc: "URL được mã hóa lồng nhau",
    at_in_url: "Ký tự @ trong URL",
    host_digits: "Chữ số trong tên miền",
    n_urls: "Số URL được trích xuất",
    n_unique_domains: "Số tên miền khác nhau",
    anchor_mismatch: "Nhãn liên kết không khớp tên miền",
    sender_domain_match: "Tên miền liên kết khớp người gửi",
    url_char_ngrams: "Mẫu ký tự trong URL",
  };
  const factors = [];
  if (email) {
    for (const [channel, weight] of Object.entries(details.explain?.channels ?? {})) {
      if (Number.isFinite(weight)) factors.push({ feature: labels[channel] ?? channel, shap_value: weight });
    }
    for (const item of details.explain?.text_terms ?? []) {
      if (typeof item?.term === "string" && Number.isFinite(item.weight)) {
        factors.push({ feature: `Từ khóa: ${item.term}`, shap_value: item.weight });
      }
    }
    for (const item of details.explain?.url_factors ?? []) {
      if (typeof item?.feature === "string" && Number.isFinite(item.contrib)) {
        factors.push({ feature: urlFeatureName(item.feature, labels), shap_value: item.contrib });
      }
    }
  } else {
    factors.push(...(Array.isArray(details.top_factors) ? details.top_factors : []));
  }
  el("factors").replaceChildren();
  el("explanation").hidden = (email ? details.provider !== "c3" : details.provider !== "c3_url") || factors.length === 0;
  for (const factor of factors) {
    if (typeof factor?.feature !== "string" || typeof factor?.shap_value !== "number" || !Number.isFinite(factor.shap_value)) continue;
    const row = document.createElement("div");
    const name = document.createElement("span");
    const value = document.createElement("strong");
    row.className = `factor ${factor.shap_value > 0 ? "positive" : factor.shap_value < 0 ? "negative" : ""}`;
    name.textContent = labels[factor.feature] ?? urlFeatureName(factor.feature, labels);
    value.textContent = `${factor.shap_value > 0 ? "+" : ""}${factor.shap_value.toFixed(4)}${email ? "" : " log-odds"}`;
    row.append(name, value);
    el("factors").append(row);
  }
  if (!el("factors").childElementCount) el("explanation").hidden = true;
}

function normalizedResult(result, kind) {
  const email = kind === "email" || result.scan_type === "email";
  const details = email ? result.analysis ?? {} : result.details ?? {};
  const label = email
    ? result.result_label
    : ["safe", "suspicious", "phishing", "malicious"].includes(result.result_label)
      ? result.result_label : result.is_phishing ? "phishing" : "safe";
  return {
    email,
    details,
    label,
    score: email ? result.confidence_score : result.risk_score,
    model: result.model_version ?? details.model_revision ?? details.model,
    risk: result.risk_level,
    detectionMethod: result.detection_method,
    processingTime: result.processing_time_ms,
    token: result.guest_share_token,
  };
}

function display(result, kind = "url") {
  const value = normalizedResult(result, kind);
  const titles = {
    safe: "Không phát hiện mối đe dọa",
    suspicious: "Hãy thận trọng",
    phishing: "Phát hiện dấu hiệu lừa đảo",
    malicious: value.email ? "Email này cần được chú ý" : "URL có dấu hiệu độc hại",
  };
  el("result").dataset.level = value.label;
  el("verdict").textContent = titles[value.label] ?? "Unknown result";
  el("meaning").textContent = value.label === "safe"
    ? "Mô hình không gắn cờ nội dung này. Đây không phải là bảo đảm rằng website hoặc người gửi đáng tin cậy."
    : value.email
      ? "Hãy xác minh người gửi qua một kênh đáng tin cậy trước khi mở liên kết hoặc chia sẻ thông tin nhạy cảm."
      : "Không nhập mật khẩu hoặc thông tin thanh toán trước khi xác minh địa chỉ website.";
  el("method").textContent = value.email
    ? value.details.provider === "c3" ? "C3-Phish · mô hình email" : "Phân tích email"
    : value.details.provider === "c3_url" ? "C3 · XGBoost (kênh URL)" : value.details.method || "Phân tích URL";
  const score = Number.isFinite(value.score) ? value.score : null;
  el("score").textContent = score === null ? "Không có dữ liệu" : displayScore(score, value.details.threshold);
  el("score").title = score === null ? "" : String(score);
  el("score-bar").style.width = `${score === null ? 0 : Math.max(0, Math.min(1, score)) * 100}%`;
  el("facts").replaceChildren();
  if (value.model) fact("Phiên bản mô hình", value.model);
  if (value.email && value.risk) fact("Mức rủi ro", ({ low: "Thấp", medium: "Trung bình", high: "Cao", critical: "Nghiêm trọng" })[value.risk] ?? value.risk);
  if (value.email && value.detectionMethod) {
    fact("Phương pháp phát hiện", ({
      ml: "Mô hình phân loại",
      cache: "Dùng kết quả từ bộ nhớ đệm",
      threat_feed: "Nguồn dữ liệu mối đe dọa",
    })[value.detectionMethod] ?? value.detectionMethod);
  }
  if (Number.isFinite(value.processingTime)) fact("Thời gian xử lý", `${value.processingTime} ms`);
  if (typeof value.details.threshold === "number" && score !== null) fact("Ngưỡng quyết định", displayScore(value.details.threshold, score));
  if (typeof value.details.scope === "string") {
    fact("Phạm vi phân tích", /^url[_ ]channel$/i.test(value.details.scope) ? "Chỉ tín hiệu URL" : value.details.scope);
  }
  if (typeof value.details.zone === "number") fact("Vùng C3", String(value.details.zone));
  if (typeof value.details.decided_by === "string") fact("Tầng đưa ra quyết định", value.details.decided_by.replace(/stage\s*([12])/i, "Tầng $1"));
  if (Number.isFinite(value.details.p_stage1)) fact("Điểm tầng 1", String(value.details.p_stage1));
  if (Number.isFinite(value.details.p_stage2)) fact("Điểm tầng 2", String(value.details.p_stage2));
  if (value.details.p_stage2 === null) fact("Phân tích tầng 2", "Đã bỏ qua");
  if (typeof value.details.flag_alpha_1pct === "boolean") fact("Cờ chính · α = 1%", value.details.flag_alpha_1pct ? "Đã gắn cờ" : "Không gắn cờ");
  if (typeof value.details["flag_alpha_0.1pct"] === "boolean") fact("Cờ nghiêm ngặt · α = 0,1%", value.details["flag_alpha_0.1pct"] ? "Đã gắn cờ" : "Không gắn cờ");
  renderExplanation(value.details, value.email);
  const supplied = value.details.note ?? value.details.caveat ?? value.details.caveats;
  el("caveat").textContent = (Array.isArray(supplied) ? supplied.join(" ") : typeof supplied === "string"
    ? supplied.startsWith("URL-only signal from the C3 XGBoost channel")
      ? "Đây là tín hiệu chỉ dựa trên địa chỉ URL từ kênh XGBoost của C3. Hệ thống không mở trang đích; điểm số không phải xác suất phishing đã hiệu chuẩn."
      : supplied
    : "Điểm số là đầu ra của mô hình, không nhất thiết là xác suất đã hiệu chuẩn.");
  if (value.email && value.details.has_header === false) {
    el("caveat").textContent += " Thiếu header/MIME gốc; kết quả có thể khác email đầy đủ. Ưu tiên tải tệp .eml trên website.";
  }
  el("details").textContent = JSON.stringify(value.details, null, 2);
  el("view-details").hidden = typeof value.token !== "string";
  el("view-details").dataset.token = value.token ?? "";
  el("result").hidden = false;
}

function stateMessage(state) {
  if (!state) return "Chưa có lượt quét tự động nào trong phiên này.";
  return ({
    scanning: "Đang phân tích bằng PhishDetect API…",
    safe: "Không phát hiện mối đe dọa · mô hình không gắn cờ nội dung này.",
    suspicious: "Đáng ngờ · hãy xem xét kết quả trước khi tiếp tục.",
    malicious: "Phishing/độc hại · tránh chia sẻ thông tin nhạy cảm.",
    suppressed: "Gmail được quét theo email đang mở; bỏ qua quét URL của Gmail.",
    unknown: vietnameseMessage(state.message ?? "Chưa có kết quả; không thể xem đây là an toàn."),
    error: vietnameseMessage(state.message ?? "Lượt quét thất bại. Hãy kiểm tra backend rồi thử lại."),
  })[state.status] ?? "Chưa có kết quả.";
}

function showAutoState(urlState, emailState, activeUrl) {
  const state = activeUrl?.startsWith("https://mail.google.com/") ? emailState : urlState;
  if (!state) {
    el("active-scan").hidden = true;
    el("result").hidden = true;
    el("view-details").hidden = true;
    return;
  }
  el("active-scan").hidden = false;
  el("active-target").textContent = state.kind === "email"
    ? "Email đang mở trong Gmail"
    : state.url ?? activeUrl ?? "Trang hiện tại";
  el("auto-message").textContent = `${stateMessage(state)}${state.redacted ? " Query và fragment đã được loại bỏ để bảo vệ dữ liệu riêng tư. Điểm và nhãn áp dụng cho URL hiển thị ở trên, có thể khác URL đầy đủ." : ""}`;
  el("auto-error").hidden = state.status !== "error";
  el("auto-error").textContent = state.status === "error" ? state.message ?? stateMessage(state) : "";
  if (state.result) display(state.result, state.kind);
  else {
    el("result").hidden = true;
    el("view-details").hidden = true;
  }
}

async function runAutoUrl() {
  if (busy) return;
  busy = true;
  scanButton.disabled = true;
  el("url").disabled = true;
  el("status").textContent = "Đang quét URL…";
  clearError();
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 100000);
  try {
    if (!(await ensureApiPermission())) throw new Error("Chrome did not grant permission to connect to the PhishDetect API.");
    const result = await requestScan(base, scanUrl(el("url").value), controller.signal);
    display(result, "url");
    el("status").textContent = "Đã hoàn tất phân tích.";
  } catch (error) {
    el("status").textContent = "";
    showError(error.name === "AbortError" ? "Quét quá thời gian chờ. Hãy kiểm tra API và dịch vụ mô hình." : error.message);
  } finally {
    clearTimeout(timeout);
    busy = false;
    scanButton.disabled = false;
    el("url").disabled = false;
  }
}

el("scan-form").addEventListener("submit", async event => {
  event.preventDefault();
  if (busy) return;
  clearError();
  el("result").hidden = true;
  try { scanUrl(el("url").value); }
  catch (error) { showError(error.message); return; }
  await runAutoUrl();
});

el("view-details").addEventListener("click", async () => {
  try {
    const link = sharedScanUrl(web, el("view-details").dataset.token);
    await chrome.tabs.create({ url: link });
  } catch (error) { showError(error.message); }
});

el("settings-form").addEventListener("submit", async event => {
  event.preventDefault();
  clearError();
  try {
    base = apiBase(el("api").value);
    web = webBase(el("web").value);
    await chrome.storage.local.set({ apiBase: base, webBase: web });
    el("api").value = base;
    el("web").value = web;
    el("status").textContent = "Đã lưu địa chỉ API và website.";
  } catch (error) { showError(error.message); }
});

el("check-api").addEventListener("click", async event => {
  const button = event.currentTarget;
  const status = el("connection-status");
  button.disabled = true;
  status.textContent = "Đang kiểm tra kết nối API…";
  status.dataset.state = "pending";
  try {
    const endpoint = apiBase(el("api").value);
    if (!(await ensureApiPermission())) throw new Error("Chrome did not grant permission to connect to the PhishDetect API.");
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 5000);
    let response;
    try {
      response = await fetch(`${endpoint}/health`, {
        method: "GET",
        credentials: "omit",
        redirect: "error",
        cache: "no-store",
        signal: controller.signal,
      });
      if (!response.ok) throw new Error(`API health check failed (HTTP ${response.status}).`);
      const health = await response.json();
      if (health?.status !== "ok") throw new Error("The API health check returned an unexpected response.");

      const engineResponse = await fetch(`${endpoint}/api/email-engine`, {
        method: "GET",
        credentials: "omit",
        redirect: "error",
        cache: "no-store",
        signal: controller.signal,
      });
      if (!engineResponse.ok) throw new Error(`Email model status check failed (HTTP ${engineResponse.status}).`);
      const engine = await engineResponse.json();
      if (engine?.provider !== "c3" || engine?.status !== "ready") {
        throw new Error(typeof engine?.message === "string" ? engine.message : "The C3 email model is not ready.");
      }
    } finally {
      clearTimeout(timeout);
    }
    status.textContent = `Kết nối được tới ${endpoint}; API, cơ sở dữ liệu, cache và C3-Phish đều sẵn sàng.`;
    status.dataset.state = "success";
  } catch (error) {
    const message = error?.name === "AbortError"
      ? "Kiểm tra kết nối quá thời gian chờ."
      : error instanceof TypeError
        ? `Không thể kết nối tới API ${el("api").value.trim()}. Hãy kiểm tra địa chỉ và backend.`
        : vietnameseMessage(error instanceof Error ? error.message : "API health check failed.");
    status.textContent = message;
    status.dataset.state = "error";
  } finally {
    button.disabled = false;
  }
});

el("auto-url").addEventListener("change", async event => {
  const enabled = event.target.checked;
  el("auto-status").textContent = "";
  try {
    if (enabled && !(await requestPermission(AUTO_URL_PERMISSION, "site access", async () => {
      const config = await chrome.storage.local.get({ autoEmailScan: false });
      const cleanup = { permissions: ["tabs", "webNavigation"], origins: AUTO_URL_PERMISSION.origins };
      if (!config.autoEmailScan) cleanup.permissions.push("scripting");
      return cleanup;
    }))) {
      event.target.checked = false;
      el("auto-status").textContent = "Chrome chưa cấp quyền truy cập website. Tự động quét URL vẫn đang tắt.";
      return;
    }
    await chrome.storage.local.set({ autoUrlScan: enabled });
    await chrome.runtime.sendMessage({ type: enabled ? "AUTO_URL_ENABLED" : "AUTO_URL_DISABLED" });
    el("auto-status").textContent = enabled
      ? "Auto URL Scan enabled. A non-blocking corner notification will show the API result."
      : "Đã tắt tự động quét URL.";
    await refreshState();
  } catch (error) {
    try {
      await chrome.storage.local.set({ autoUrlScan: !enabled });
      if (enabled) {
        const config = await chrome.storage.local.get({ autoEmailScan: false });
        const permissionToRemove = { permissions: ["tabs", "webNavigation"], origins: AUTO_URL_PERMISSION.origins };
        if (!config.autoEmailScan) permissionToRemove.permissions.push("scripting");
        await chrome.permissions.remove(permissionToRemove);
      }
    } catch {
      el("auto-status").textContent = "Không thể khôi phục cài đặt quét URL. Hãy kiểm tra quyền extension.";
    }
    event.target.checked = !enabled;
    if (!el("auto-status").textContent) el("auto-status").textContent = vietnameseMessage(error instanceof Error ? error.message : "Could not update Auto URL Scan. Check extension permissions.");
  }
});

el("auto-email").addEventListener("change", async event => {
  const enabled = event.target.checked;
  el("auto-status").textContent = "";
  if (enabled) {
    event.target.checked = false;
    el("email-consent").hidden = false;
    return;
  }
  el("email-consent").hidden = true;
  try {
    await chrome.storage.local.set({ autoEmailScan: false });
    await chrome.runtime.sendMessage({ type: "AUTO_EMAIL_DISABLED" });
    el("auto-status").textContent = "Đã tắt tự động quét email.";
    await refreshState();
  } catch {
    try {
      await chrome.storage.local.set({ autoEmailScan: true });
    } catch {
      el("auto-status").textContent = "Không thể khôi phục cài đặt quét email. Hãy kiểm tra quyền extension.";
    }
    event.target.checked = true;
    if (!el("auto-status").textContent) el("auto-status").textContent = "Không thể cập nhật quét email. Hãy kiểm tra quyền extension.";
  }
});

el("confirm-email").addEventListener("click", async () => {
  const button = el("confirm-email");
  button.disabled = true;
  el("auto-status").textContent = "Đang chờ bạn cấp quyền Gmail và quyền kết nối API cục bộ. Hãy bấm “Cho phép” trong hộp thoại của trình duyệt (hiện ở phía trên cửa sổ). Chưa có kết nối nào được thực hiện.";
  try {
    const apiOrigin = apiPermissionOrigin(el("api").value);
    const requiredPermission = {
      ...AUTO_EMAIL_PERMISSION,
      origins: [...AUTO_EMAIL_PERMISSION.origins, apiOrigin],
    };
    if (!(await requestPermission(requiredPermission, "Gmail and the local PhishDetect API", async () => {
      const config = await chrome.storage.local.get({ autoUrlScan: false });
      const cleanup = { origins: [...AUTO_EMAIL_PERMISSION.origins] };
      if (!config.autoUrlScan) cleanup.origins.push(apiOrigin);
      if (!config.autoUrlScan) cleanup.permissions = ["scripting"];
      return cleanup;
    }))) {
      el("auto-status").textContent = "Chrome chưa cấp đủ quyền Gmail và kết nối API. Tự động quét email vẫn đang tắt.";
      return;
    }
    el("auto-status").textContent = "Đã cấp quyền Gmail. Đang bật quét cho email đang mở…";
    await chrome.storage.local.set({ autoEmailScan: true });
    const result = await sendRuntimeMessage({ type: "AUTO_EMAIL_ENABLED" });
    if (result?.status === "error") throw new Error(result.message);
    if (!result?.ok) throw new Error("The Gmail content script could not be started.");
    el("auto-email").checked = true;
    el("email-consent").hidden = true;
    el("auto-status").textContent = result.gmailTabs > 0
      ? "Đã bật bảo vệ Gmail. Email đang mở sẽ được quét; URL Gmail không bị quét riêng."
      : "Đã bật bảo vệ Gmail. Mở hoặc tải lại Gmail để bắt đầu quét email đang xem.";
    await refreshState();
  } catch (error) {
    try { await chrome.storage.local.set({ autoEmailScan: false }); }
    catch { el("auto-status").textContent = "Không thể lưu trạng thái tắt. Hãy kiểm tra cài đặt extension."; }
    try { await sendRuntimeMessage({ type: "AUTO_EMAIL_DISABLED" }); }
    catch (cleanupError) { console.error("Could not stop Gmail scanning after enabling failed.", cleanupError); }
    try {
      const config = await chrome.storage.local.get({ autoUrlScan: false });
      const permissionToRemove = { origins: [...AUTO_EMAIL_PERMISSION.origins] };
      if (!config.autoUrlScan) permissionToRemove.origins.push(apiPermissionOrigin(el("api").value));
      if (!config.autoUrlScan) permissionToRemove.permissions = ["scripting"];
      await chrome.permissions.remove(permissionToRemove);
    }
    catch { el("auto-status").textContent = "Không thể gỡ quyền Gmail. Hãy kiểm tra cài đặt extension trong Chrome."; }
    el("auto-email").checked = false;
    const message = error instanceof Error ? error.message : "Could not enable Gmail scanning.";
    el("auto-status").textContent = vietnameseMessage(message);
    if (/did not respond in time/i.test(message)) {
      el("auto-status").textContent = "Service worker không phản hồi. Hãy mở chrome://extensions, kiểm tra lỗi PhishDetect rồi tải lại extension.";
    }
  } finally {
    button.disabled = false;
  }
});

el("cancel-email").addEventListener("click", () => {
  el("email-consent").hidden = true;
  el("auto-email").checked = false;
  el("auto-status").textContent = "Tự động quét email vẫn đang tắt. Không có email nào được gửi.";
});

async function refreshState() {
  try {
    const state = await chrome.runtime.sendMessage({ type: "GET_ACTIVE_STATE" });
    if (!state?.settings) return;
    base = apiBase(state.settings.apiBase || DEFAULT_API);
    web = webBase(state.settings.webBase || base);
    el("api").value = base;
    el("web").value = web;
    el("auto-url").checked = Boolean(state.settings.autoUrlScan);
    el("auto-email").checked = Boolean(state.settings.autoEmailScan);
    if (state.tab?.url) {
      try { el("url").value = scanUrl(state.tab.url); }
      catch { el("url").value = ""; }
    }
    if (state.protectionError?.message) el("auto-status").textContent = vietnameseMessage(state.protectionError.message);
    if (state.permissionCleanupError) el("auto-status").textContent = vietnameseMessage(state.permissionCleanupError);
    showAutoState(state.urlState, state.emailState, state.tab?.url);
  } catch {
    el("auto-status").textContent = "Không lấy được trạng thái quét tự động. Bạn vẫn có thể quét URL thủ công.";
  }
}

chrome.storage.onChanged.addListener((changes, area) => {
  if (area !== "session") return;
  if (changes.latestEmail || Object.keys(changes).some(key => key.startsWith("tab:") || key.startsWith("email:"))) refreshState();
});

refreshState();
