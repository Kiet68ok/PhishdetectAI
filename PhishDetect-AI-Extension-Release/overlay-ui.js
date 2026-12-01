(() => {
  const managerKey = "__phishDetectOverlayManager";
  if (window[managerKey]) return;

  let host;
  let activeKind = "";
  let dismissed;
  let safeTimer;

  const styleText = `
    :host{all:initial;position:fixed!important;top:16px!important;right:16px!important;z-index:2147483647!important;display:block!important;width:min(420px,calc(100vw - 32px))!important;max-height:calc(100vh - 32px)!important;pointer-events:none!important;color:#edf3ff!important;font:13px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif!important}
    *{box-sizing:border-box}
    .card{pointer-events:auto;max-height:calc(100vh - 32px);overflow:auto;border:1px solid #314c73;border-radius:15px;background:#0d1a2d;box-shadow:0 12px 38px #0008;color:#edf3ff}
    .header{display:flex;align-items:center;gap:9px;padding:12px 13px;border-bottom:1px solid #243956}
    .brand{display:flex;align-items:center;gap:8px;min-width:0;color:#a9d1ff;font-weight:750}
    .mark{display:grid;place-items:center;flex:0 0 27px;width:27px;height:29px;border:1px solid #5d92d9;border-radius:8px 8px 12px 12px;background:#17355c;font-size:16px}
    .title{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
    .controls{display:flex;gap:5px;margin-left:auto}
    button{border:1px solid #385578;border-radius:7px;padding:5px 8px;background:#182e4b;color:#edf3ff;font:600 11px system-ui,sans-serif;cursor:pointer}
    button:hover{filter:brightness(1.15)}
    button:focus-visible{outline:2px solid #72b2ff;outline-offset:2px}
    .icon{width:27px;height:27px;padding:0;font-size:15px}
    .body{padding:12px 14px 14px}
    .reportline{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;color:#95aac8;font-size:9px;letter-spacing:.08em}
    .pill{display:inline-flex;align-items:center;max-width:100%;padding:3px 7px;border:1px solid #385578;border-radius:99px;background:#182e4b;color:#cfe3ff;font-size:10px;font-weight:700;letter-spacing:0}
    .safe .pill{border-color:#28735e;background:#102d2a;color:#b9ffe8}
    .suspicious .pill{border-color:#92722a;background:#342c1a;color:#ffe5a7}
    .malicious .pill,.error .pill{border-color:#873247;background:#341d2a;color:#ffc6d2}
    .score-card{margin:10px 0;padding:10px;border:1px solid #253a5f;border-radius:10px;background:#101f36}
    .score-heading{display:flex;align-items:center;justify-content:space-between;gap:10px;color:#a9bad7;font-size:10px}
    .score-number{display:block;margin-top:3px;font:700 23px/1.2 ui-monospace,monospace;color:#edf3ff}
    .score-caption{display:block;margin-top:2px;color:#95aac8;font-size:10px}
    .meter-labels,.meter-values{display:flex;justify-content:space-between;gap:8px;color:#95aac8;font-size:9px}
    .meter{position:relative;height:8px;margin:7px 0;border-radius:8px;background:#223958;overflow:visible}
    .meter-fill{height:100%;border-radius:inherit;background:#72b2ff}
    .safe .meter-fill{background:#5be0b3}
    .suspicious .meter-fill{background:#f4c66d}
    .malicious .meter-fill{background:#ff7189}
    .threshold-marker{position:absolute;top:-3px;width:2px;height:14px;background:#fff;box-shadow:0 0 0 1px #0d1a2d}
    .context{margin:10px 0;padding:10px;border:1px solid #253a5f;border-radius:10px;background:#101f36}
    .context h3{margin:0 0 8px;font-size:12px;color:#d9e7fa}
    .context p{margin:7px 0 0;font-size:10px;color:#95aac8}
    .stage-grid{display:grid;grid-template-columns:1fr 1fr;gap:7px}
    .stage{padding:8px;border:1px solid #253a5f;border-radius:8px;background:#091426}
    .stage span,.stage small{display:block;color:#95aac8;font-size:9px}
    .stage strong{display:block;margin:3px 0;color:#edf3ff;font:700 14px ui-monospace,monospace}
    .factor-list{display:grid;gap:8px;margin:8px 0}
    .factor-heading{display:flex;justify-content:space-between;gap:8px;font-size:10px}
    .factor-heading span{color:#bac9df;overflow-wrap:anywhere}
    .factor-heading b{font:600 10px ui-monospace,monospace}
    .factor-track{position:relative;height:5px;margin-top:4px;border-radius:5px;background:linear-gradient(90deg,#223958 49.5%,#54749d 49.5%,#54749d 50.5%,#223958 50.5%);overflow:hidden}
    .factor-track i{position:absolute;top:0;height:100%;border-radius:inherit}
    .factor-track i.positive{background:#ff7189}
    .factor-track i.negative{background:#5be0b3}
    .factor-track i.neutral{background:#a9bad7}
    h2{margin:0 0 6px;font-size:16px;line-height:1.3;letter-spacing:-.02em}
    p{margin:0 0 10px;color:#bac9df}
    .target{max-height:54px;overflow:auto;overflow-wrap:anywhere;padding:7px 9px;border:1px solid #253a5f;border-radius:8px;background:#091426;color:#9eb4d2;font:10px/1.5 ui-monospace,monospace}
    .state{display:flex;align-items:center;gap:8px;margin:10px 0;padding:9px 10px;border-left:3px solid #72b2ff;border-radius:4px 8px 8px 4px;background:#142b48;color:#d7e8ff}
    .safe .state{border-color:#5be0b3;background:#102d2a;color:#b9ffe8}
    .suspicious .state{border-color:#f4c66d;background:#342c1a;color:#ffe5a7}
    .malicious .state,.error .state{border-color:#ff7189;background:#341d2a;color:#ffc6d2}
    .unknown .state{border-color:#a9bad7;background:#202b3b}
    .spinner{width:13px;height:13px;flex:none;border:2px solid #54749d;border-top-color:#a9d1ff;border-radius:50%;animation:spin .8s linear infinite}
    @keyframes spin{to{transform:rotate(360deg)}}
    dl{display:grid;grid-template-columns:minmax(94px,118px) minmax(0,1fr);gap:6px 10px;margin:10px 0;font-size:11px}
    dt{color:#95aac8}dd{margin:0;overflow-wrap:anywhere}
    h3{margin:12px 0 5px;font-size:11px;color:#a9d1ff}
    ul{padding-left:17px;margin:4px 0 9px;color:#bac9df;font-size:11px}
    li{margin:3px 0;overflow-wrap:anywhere}
    details{border-top:1px solid #253a5f;padding-top:8px;margin-top:9px}
    summary{cursor:pointer;color:#9bcaff;font-size:11px}
    pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:160px;overflow:auto;color:#bac9df;font:10px/1.45 ui-monospace,monospace}
    .actions{display:flex;gap:7px;flex-wrap:wrap;margin-top:11px}
    .primary{border-color:#3475ff;background:#2459d9}
    .foot{margin:9px 0 0;font-size:10px;color:#8196b3}
    .card.minimized .body,.card.minimized .header{border-bottom:0}
    .card.minimized .body{display:none}
    .card.minimized .header{padding:8px 9px}
    .card.minimized .mark{width:24px;height:25px;flex-basis:24px}
    @media(max-width:480px){:host{top:8px!important;right:8px!important;width:min(420px,calc(100vw - 16px))!important;max-height:calc(100vh - 16px)!important}.card{max-height:calc(100vh - 16px)}}
  `;

  function appendText(parent, tag, text, className) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    element.textContent = String(text);
    parent.append(element);
    return element;
  }

  function appendFact(list, label, value) {
    if (value === undefined || value === null || value === "") return;
    appendText(list, "dt", label);
    appendText(list, "dd", value);
  }

  const CHANNEL_LABELS = {
    URL: "Tín hiệu URL",
    Header: "Header email gốc",
    Text: "Văn bản email",
    BodyStructure: "Cấu trúc nội dung",
  };
  const FEATURE_LABELS = {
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
    is_ip: "Dùng địa chỉ IP làm tên máy chủ",
    has_port: "Có cổng chỉ định",
    has_https: "Có HTTPS trong địa chỉ",
    is_https: "Có HTTPS trong địa chỉ",
    risky_tld: "Hậu tố tên miền có rủi ro",
    punycode: "Tên miền dùng Punycode",
    shortener: "Dịch vụ rút gọn URL",
    dslash_path: "Đường dẫn có hai dấu gạch chéo",
    nested_enc: "URL được mã hóa lồng nhau",
    at_in_url: "Ký tự @ trong URL",
    host_digits: "Chữ số trong tên miền",
    u_n_urls: "Số URL được trích xuất",
    u_n_unique_domains: "Số tên miền khác nhau",
    u_anchor_mismatch: "Nhãn liên kết không khớp tên miền",
    u_sender_domain_match: "Tên miền liên kết khớp người gửi",
    url_char_ngrams: "Mẫu ký tự trong URL",
  };
  const AGGREGATION_LABELS = { max: "Cao nhất", mean: "Trung bình", min: "Thấp nhất" };

  function formatNumber(value, digits = 4) {
    return Number.isFinite(value) ? Number(value).toFixed(digits) : "";
  }

  function decisionNumber(score, threshold) {
    if (Number.isFinite(threshold) && score !== threshold && score.toFixed(4) === threshold.toFixed(4)) {
      for (let digits = 5; digits <= 15; digits++) {
        if (score.toFixed(digits) !== threshold.toFixed(digits)) return score.toFixed(digits);
      }
      return String(score);
    }
    return score.toFixed(4);
  }

  function localizedLabel(value, email) {
    if (value === "safe") return "Không phát hiện mối đe dọa";
    if (value === "suspicious") return "Đáng ngờ";
    if (value === "phishing") return "Phishing";
    if (value === "malicious") return email ? "Email độc hại" : "URL có dấu hiệu lừa đảo";
    return "Chưa xác định";
  }

  function localizedRisk(value) {
    return ({ low: "Thấp", medium: "Trung bình", high: "Cao", critical: "Nghiêm trọng" })[value] ?? value;
  }

  function localizedStage(value) {
    if (typeof value !== "string") return value;
    const match = value.match(/stage\s*([12])/i);
    return match ? `Tầng ${match[1]}` : value;
  }

  function localizedFeature(raw) {
    const aggregate = raw.match(/^u_(.+)_(max|mean|min)$/);
    if (aggregate) {
      const name = FEATURE_LABELS[aggregate[1]] ?? aggregate[1].replaceAll("_", " ");
      return `${name} (${AGGREGATION_LABELS[aggregate[2]]})`;
    }
    const name = raw.startsWith("u_any_") ? raw.slice(6) : raw;
    const label = FEATURE_LABELS[name] ?? name.replaceAll("_", " ");
    return label.charAt(0).toLocaleUpperCase("vi-VN") + label.slice(1);
  }

  function localizedMessage(message) {
    if (typeof message !== "string" || !message) return "Dịch vụ chưa trả về kết luận. Kết quả này không đồng nghĩa với an toàn.";
    if (/anonymous extension request/i.test(message)) return "Máy chủ yêu cầu xác thực cho lượt quét này; extension không gửi token tài khoản.";
    if (/refused this extension request/i.test(message)) return "Máy chủ từ chối yêu cầu extension. Hãy thử lại sau hoặc liên hệ quản trị viên.";
    if (/server encountered an error|could not reach its analysis service/i.test(message)) return "Máy chủ PhishDetect hoặc dịch vụ phân tích đang gặp lỗi. Chưa có kết luận an toàn.";
    const unreachable = message.match(/Cannot reach the PhishDetect API at (https?:\/\/[^\s.]+(?:\.[^\s.]+)+(?:\:\d+)?)/i);
    if (unreachable) return `Không thể kết nối tới API ${unreachable[1]}. Hãy kiểm tra kết nối Internet và thử lại.`;
    if (/does not have permission to connect to the production API/i.test(message)) return "Chrome chưa cấp quyền kết nối tới API PhishDetect. Hãy tải lại extension và kiểm tra Site access trong Chrome.";
    if (/cannot reach|failed to fetch|backend connection|offline/i.test(message)) return "Không thể kết nối PhishDetect API. Chưa có kết luận an toàn cho lượt quét này.";
    if (/timed out|timeout/i.test(message)) return "Quét quá thời gian chờ. Hãy kiểm tra API và dịch vụ mô hình.";
    if (/no data was sent/i.test(message)) {
      if (/body/i.test(message)) return "Không đọc được nội dung email đang mở. Không có dữ liệu nào được gửi.";
      return "Email không đáp ứng giới hạn quét. Không có dữ liệu nào được gửi.";
    }
    if (/could not read the open email/i.test(message)) return "Không đọc được nội dung email đang mở. Không có dữ liệu nào được gửi.";
    if (/permission was removed|scanning is disabled/i.test(message)) return "Đã tắt quét Gmail hoặc quyền truy cập đã bị thu hồi.";
    if (/too many scans|rate limit/i.test(message)) return "Đã vượt giới hạn lượt quét. Vui lòng đợi rồi thử lại.";
    if (/service is not ready|not ready/i.test(message)) return "Dịch vụ quét chưa sẵn sàng. Hãy kiểm tra backend và mô hình.";
    if (/unexpected result|no recognized result|did not return a verdict/i.test(message)) return "API trả về dữ liệu không đủ để xác định kết quả.";
    return message;
  }

  function ensureHost() {
    if (host?.isConnected) return host.shadowRoot;
    host = document.createElement("div");
    host.setAttribute("role", "presentation");
    const shadow = host.attachShadow({ mode: "open" });
    const style = document.createElement("style");
    style.textContent = styleText;
    shadow.append(style);
    document.documentElement.append(host);
    return shadow;
  }

  function isDismissed(kind, key) {
    if (dismissed?.kind === kind && dismissed.key === key) return true;
    if (dismissed) dismissed = undefined;
    return false;
  }

  function cardFor(kind, title, key) {
    activeKind = kind;
    clearTimeout(safeTimer);
    const root = ensureHost();
    root.querySelector(".card")?.remove();
    const card = document.createElement("section");
    card.className = "card";
    card.setAttribute("aria-live", "polite");
    card.dataset.kind = kind;
    const header = document.createElement("header");
    header.className = "header";
    const brand = document.createElement("div");
    brand.className = "brand";
    appendText(brand, "span", "P", "mark");
    appendText(brand, "span", title || "PhishDetect", "title");
    const controls = document.createElement("div");
    controls.className = "controls";
    const minimize = appendText(controls, "button", "−", "icon");
    minimize.type = "button";
    minimize.setAttribute("aria-label", "Thu gọn thông báo");
    minimize.addEventListener("click", () => {
      const minimized = card.classList.toggle("minimized");
      minimize.textContent = minimized ? "+" : "−";
      minimize.setAttribute("aria-label", minimized ? "Mở rộng thông báo" : "Thu gọn thông báo");
    });
    const close = appendText(controls, "button", "×", "icon");
    close.type = "button";
    close.setAttribute("aria-label", "Đóng thông báo");
    close.addEventListener("click", () => {
      dismissed = { kind, key };
      clear(kind, true);
    });
    header.append(brand, controls);
    const body = document.createElement("div");
    body.className = "body";
    card.append(header, body);
    root.append(card);
    return { card, body };
  }

  function showScanning(kind, target, key = target) {
    if (isDismissed(kind, key)) return;
    const { card, body } = cardFor(kind, "PhishDetect · Đang phân tích", key);
    card.classList.add("scanning");
    appendText(body, "div", kind === "email" ? "PHÂN TÍCH EMAIL" : "PHÂN TÍCH URL", "reportline");
    appendText(body, "h2", kind === "email" ? "Đang kiểm tra email đang mở" : "Đang kiểm tra địa chỉ website");
    if (target) appendText(body, "div", target, "target");
    const state = document.createElement("div");
    state.className = "state";
    const spinner = document.createElement("span");
    spinner.className = "spinner";
    spinner.setAttribute("aria-hidden", "true");
    state.append(spinner, document.createTextNode("PhishDetect đang phân tích bằng API…"));
    body.append(state);
  }

  function addIndicators(container, result, email) {
    const details = email ? result.analysis ?? {} : result.details ?? {};
    const sections = [];
    if (email) {
      const explain = details.explain ?? {};
      const channels = Object.entries(explain.channels ?? {})
        .filter(([, value]) => Number.isFinite(value))
        .map(([name, value]) => ({ name: CHANNEL_LABELS[name] ?? name, value }));
      const terms = (explain.text_terms ?? [])
        .filter(item => typeof item?.term === "string" && Number.isFinite(item.weight))
        .map(item => ({ name: item.term, value: item.weight }));
      const urlFactors = (explain.url_factors ?? [])
        .filter(item => typeof item?.feature === "string" && Number.isFinite(item.contrib))
        .map(item => ({ name: localizedFeature(item.feature), value: item.contrib }));
      if (channels.length) sections.push(["Đóng góp theo kênh tín hiệu", channels]);
      if (terms.length) sections.push(["Tín hiệu văn bản · tầng 1", terms]);
      if (urlFactors.length) sections.push(["Đóng góp từ URL · TreeSHAP", urlFactors]);
    } else {
      const factors = (details.top_factors ?? [])
        .filter(item => typeof item?.feature === "string" && Number.isFinite(item.shap_value))
        .map(item => ({
          name: localizedFeature(item.feature),
          value: item.shap_value,
          rawName: item.feature,
        }));
      if (factors.length) sections.push(["Các dấu hiệu ảnh hưởng đến điểm URL", factors]);
    }
    if (sections.length) {
      const evidence = document.createElement("section");
      evidence.className = "context";
      appendText(evidence, "h3", "Bằng chứng");
      for (const [title, entries] of sections) {
        appendText(evidence, "p", title);
        const scale = Math.max(0.001, ...entries.map(entry => Math.abs(entry.value)));
        const list = document.createElement("div");
        list.className = "factor-list";
        for (const entry of entries.slice(0, 8)) {
          const row = document.createElement("div");
          const heading = document.createElement("div");
          heading.className = "factor-heading";
          appendText(heading, "span", entry.name);
          appendText(heading, "b", `${entry.value > 0 ? "+" : ""}${formatNumber(entry.value, 3)}`);
          const track = document.createElement("div");
          track.className = "factor-track";
          const bar = document.createElement("i");
          bar.className = entry.value > 0 ? "positive" : entry.value < 0 ? "negative" : "neutral";
          const width = Math.abs(entry.value) / scale * 50;
          bar.style.left = entry.value >= 0 ? "50%" : `${50 - width}%`;
          bar.style.width = `${width}%`;
          track.append(bar);
          if (entry.rawName) appendText(row, "small", entry.rawName);
          row.append(heading, track);
          list.append(row);
        }
        evidence.append(list);
      }
      appendText(evidence, "p", "Các giá trị giải thích có thể dùng thang đo khác nhau; không phải xác suất phishing.");
      container.append(evidence);
    }
    const note = details.note ?? details.caveat ?? details.caveats;
    if (typeof note === "string" && note) appendText(container, "p", localizedNote(note), "foot");
    else if (Array.isArray(note) && note.length) appendText(container, "p", note.map(localizedNote).join(" "), "foot");
  }

  function localizedNote(note) {
    if (typeof note !== "string") return String(note);
    if (note.startsWith("URL-only signal from the C3 XGBoost channel")) {
      return "Đây là tín hiệu chỉ dựa trên địa chỉ URL từ kênh XGBoost của C3. Hệ thống không mở trang đích; điểm số không phải xác suất phishing đã hiệu chuẩn.";
    }
    return note;
  }

  function cleanResult(result, email) {
    const copy = { ...result };
    delete copy.guest_share_token;
    delete copy.input_data;
    if (email && copy.analysis && typeof copy.analysis === "object") {
      copy.analysis = { ...copy.analysis };
      delete copy.analysis.explain;
    }
    if (!email && copy.details && typeof copy.details === "object") {
      copy.details = { ...copy.details };
    }
    return copy;
  }

  function showResult(kind, state, target, key = target) {
    if (isDismissed(kind, key)) return;
    const email = kind === "email";
    const result = state?.result ?? {};
    const details = email ? result.analysis ?? {} : result.details ?? {};
    const label = state?.status ?? "unknown";
    const titles = {
      safe: "Không phát hiện mối đe dọa",
      suspicious: "Hãy thận trọng",
      malicious: email ? "Email này cần được chú ý" : "Phát hiện dấu hiệu lừa đảo",
      unknown: "Chưa xác định được kết quả",
      error: "Không thể hoàn tất lượt quét",
    };
    const title = titles[label] ?? titles.unknown;
    const { card, body } = cardFor(kind, "PhishDetect · Báo cáo quét", key);
    card.classList.add(["safe", "suspicious", "malicious", "error"].includes(label) ? label : "unknown");
    const reportLine = document.createElement("div");
    reportLine.className = "reportline";
    appendText(reportLine, "span", email ? "PHÂN TÍCH EMAIL" : "PHÂN TÍCH URL");
    if (Number.isFinite(state?.updatedAt)) {
      appendText(reportLine, "span", new Date(state.updatedAt).toLocaleString("vi-VN"));
    }
    body.append(reportLine);
    appendText(body, "span", localizedLabel(result.result_label ?? label, email), "pill");
    appendText(body, "h2", title);
    if (target) appendText(body, "div", target, "target");
    const stateMessage = label === "safe"
      ? "Mô hình không gắn cờ nội dung này. Đây không phải là bảo đảm rằng website hoặc người gửi đáng tin cậy."
      : label === "suspicious"
        ? "Hãy xác minh website hoặc người gửi qua một kênh đáng tin cậy trước khi cung cấp thông tin nhạy cảm."
        : label === "malicious"
          ? "Không mở liên kết, nhập mật khẩu hoặc cung cấp thông tin nhạy cảm trước khi xác minh."
          : `${localizedMessage(state?.message)} Đây không phải là kết quả an toàn.`;
    appendText(body, "div", stateMessage, "state");

    if (state?.result) {
      const score = email ? result.confidence_score : result.risk_score;
      const threshold = !email && Number.isFinite(details.threshold) ? details.threshold : undefined;
      if (Number.isFinite(score)) {
        const scoreCard = document.createElement("section");
        scoreCard.className = "score-card";
        const scoreHeading = document.createElement("div");
        scoreHeading.className = "score-heading";
        appendText(scoreHeading, "span", "Điểm mô hình");
        appendText(scoreHeading, "span", email ? "Đầu ra cascade email" : "Đầu ra kênh URL");
        scoreCard.append(scoreHeading);
        appendText(scoreCard, "strong", decisionNumber(score, threshold), "score-number");
        appendText(scoreCard, "span", email
          ? "Đầu ra mô hình, không phải xác suất đã hiệu chuẩn."
          : "Điểm số không phải xác suất phishing đã hiệu chuẩn.", "score-caption");
        if (threshold !== undefined) {
          const labels = document.createElement("div");
          labels.className = "meter-labels";
          appendText(labels, "span", "Tín hiệu thấp hơn");
          appendText(labels, "span", "Tín hiệu cao hơn");
          scoreCard.append(labels);
        }
        const meter = document.createElement("div");
        meter.className = "meter";
        meter.setAttribute("role", "img");
        meter.setAttribute("aria-label", `Điểm mô hình ${decisionNumber(score, threshold)}${threshold !== undefined ? `; ngưỡng quyết định ${decisionNumber(threshold, score)}` : ""}`);
        const fill = document.createElement("div");
        fill.className = "meter-fill";
        fill.style.width = `${Math.max(0, Math.min(1, score)) * 100}%`;
        meter.append(fill);
        if (threshold !== undefined) {
          const marker = document.createElement("i");
          marker.className = "threshold-marker";
          marker.style.left = `${Math.max(0, Math.min(1, threshold)) * 100}%`;
          meter.append(marker);
        }
        scoreCard.append(meter);
        if (threshold !== undefined) {
          const values = document.createElement("div");
          values.className = "meter-values";
          appendText(values, "span", `Ngưỡng: ${decisionNumber(threshold, score)}`);
          appendText(values, "span", `Điểm: ${decisionNumber(score, threshold)}`);
          scoreCard.append(values);
        }
        if (!email) appendText(scoreCard, "p", "Chỉ phân tích dấu hiệu trong địa chỉ URL; không truy cập trang đích.", "foot");
        body.append(scoreCard);
      }

      const facts = document.createElement("dl");
      appendFact(facts, "Phân loại", localizedLabel(result.result_label ?? (email ? undefined : result.is_phishing ? "phishing" : "safe"), email));
      appendFact(facts, "Mức rủi ro", localizedRisk(result.risk_level));
      const detectionMethod = email
        ? details.provider === "c3" ? "C3-Phish · mô hình email" : ({ ml: "Mô hình phân loại", cache: "Bộ nhớ đệm", threat_feed: "Nguồn dữ liệu mối đe dọa" })[result.detection_method] ?? result.detection_method
        : details.provider === "c3_url" ? "C3 · XGBoost (kênh URL)" : details.provider;
      appendFact(facts, "Phương pháp phát hiện", detectionMethod);
      appendFact(facts, "Phiên bản mô hình", result.model_version ?? details.meta?.model ?? details.model);
      appendFact(facts, "Thời gian xử lý", Number.isFinite(result.processing_time_ms) ? `${result.processing_time_ms} ms` : undefined);
      appendFact(facts, "Ngưỡng quyết định", details.threshold);
      appendFact(facts, "Phạm vi phân tích", typeof details.scope === "string" && /^url[_ ]channel$/i.test(details.scope) ? "Chỉ tín hiệu URL" : details.scope);
      appendFact(facts, "Vùng C3", details.zone);
      appendFact(facts, "Tầng đưa ra quyết định", localizedStage(details.decided_by));
      appendFact(facts, "Điểm tầng 1", formatNumber(details.p_stage1));
      appendFact(facts, "Điểm tầng 2", details.p_stage2 === null ? "Đã bỏ qua" : formatNumber(details.p_stage2));
      appendFact(facts, "Số liên kết được phát hiện", details.n_urls);
      appendFact(facts, "Header email gốc", typeof details.has_header === "boolean" ? details.has_header ? "Có" : "Chưa được cung cấp" : undefined);
      appendFact(facts, "Có URL trong email", typeof details.has_url === "boolean" ? details.has_url ? "Có" : "Không" : undefined);
      appendFact(facts, "Cờ chính · α = 1%", typeof details.flag_alpha_1pct === "boolean" ? details.flag_alpha_1pct ? "Đã gắn cờ" : "Không gắn cờ" : undefined);
      appendFact(facts, "Cờ nghiêm ngặt · α = 0,1%", typeof details["flag_alpha_0.1pct"] === "boolean" ? details["flag_alpha_0.1pct"] ? "Đã gắn cờ" : "Không gắn cờ" : undefined);
      if (facts.childElementCount) body.append(facts);

      if (email && details.provider === "c3" && (Number.isFinite(details.p_stage1) || details.p_stage2 === null || Number.isFinite(details.p_stage2))) {
        const context = document.createElement("section");
        context.className = "context";
        appendText(context, "h3", "Chi tiết kết luận · Cascade hai tầng");
        const stages = document.createElement("div");
        stages.className = "stage-grid";
        if (Number.isFinite(details.p_stage1)) {
          const stage = document.createElement("div");
          stage.className = "stage";
          appendText(stage, "span", "TẦNG 1 · PHÂN TÍCH NHANH");
          appendText(stage, "strong", formatNumber(details.p_stage1));
          appendText(stage, "small", "Tín hiệu văn bản, URL và header email");
          stages.append(stage);
        }
        if (Number.isFinite(details.p_stage2) || details.p_stage2 === null) {
          const stage = document.createElement("div");
          stage.className = "stage";
          appendText(stage, "span", "TẦNG 2 · PHÂN TÍCH CHUYÊN SÂU");
          appendText(stage, "strong", details.p_stage2 === null ? "Đã bỏ qua" : formatNumber(details.p_stage2));
          appendText(stage, "small", details.p_stage2 === null ? "Mô hình dừng sớm sau tầng 1" : "Điểm do API trả về");
          stages.append(stage);
        }
        context.append(stages);
        body.append(context);
      }
      addIndicators(body, result, email);
      const disclosure = document.createElement("details");
      appendText(disclosure, "summary", "Chi tiết dữ liệu API trả về");
      appendText(disclosure, "pre", JSON.stringify(cleanResult(result, email), null, 2));
      body.append(disclosure);

      if (typeof result.guest_share_token === "string") {
        const view = appendText(body, "button", "Xem báo cáo trên PhishDetect", "primary");
        view.type = "button";
        view.addEventListener("click", async () => {
          view.disabled = true;
          try {
            const response = await chrome.runtime.sendMessage({
              type: "OPEN_SHARED_SCAN",
              token: result.guest_share_token,
            });
            if (!response?.ok) throw new Error(response?.message || "Không thể mở báo cáo được chia sẻ.");
          } catch (error) {
            appendText(body, "p", error instanceof Error ? localizedMessage(error.message) : "Không thể mở báo cáo được chia sẻ.");
            view.disabled = false;
          }
        });
      }
    }

    if (!email && state?.redacted) appendText(body, "p", "Đã bỏ query và fragment để bảo vệ dữ liệu riêng tư. Điểm và nhãn áp dụng cho URL đã xử lý ở trên, có thể khác URL đầy đủ.", "foot");
    if (email) appendText(body, "p", "Phân tích dùng chủ đề, người gửi, văn bản và đích liên kết đọc được trong Gmail. Thiếu header/MIME gốc; kết quả có thể khác email đầy đủ. Ưu tiên tải tệp .eml trên website.", "foot");
    const nextStep = document.createElement("section");
    nextStep.className = "context";
    appendText(nextStep, "h3", label === "safe" ? "Bạn nên làm gì?" : "Tạm dừng và xác minh");
    appendText(nextStep, "p", label === "safe"
      ? "Kết quả này không đảm bảo nội dung an toàn tuyệt đối. Hãy tự kiểm tra người gửi và địa chỉ đích trước khi chia sẻ thông tin."
      : email
        ? "Xác minh người gửi qua một kênh đáng tin cậy trước khi mở liên kết, chia sẻ thông tin đăng nhập hoặc chuyển tiền."
        : "Không nhập mật khẩu hoặc thông tin thanh toán trước khi xác minh địa chỉ website.");
    body.append(nextStep);
    if (label === "safe") {
      safeTimer = setTimeout(() => {
        if (activeKind !== kind || !host?.isConnected) return;
        const card = host.shadowRoot.querySelector(".card");
        const minimize = card?.querySelector('[aria-label="Thu gọn thông báo"]');
        if (minimize) minimize.click();
      }, 7000);
    }
  }

  function clear(kind, preserveDismissal = false) {
    if (kind && activeKind && kind !== activeKind) return;
    if (kind && !activeKind && !host && dismissed?.kind !== kind) return;
    clearTimeout(safeTimer);
    host?.remove();
    host = null;
    if (!preserveDismissal && dismissed?.kind === kind) dismissed = undefined;
    activeKind = "";
  }

  window[managerKey] = { showScanning, showResult, clear };
})();
