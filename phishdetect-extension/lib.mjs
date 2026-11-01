export const DEFAULT_API = "http://127.0.0.1:18000";

export function apiBase(value) {
  let parsed;
  try { parsed = new URL(value.trim()); } catch { throw new Error("Enter a local API address, for example http://127.0.0.1:18000."); }
  if (parsed.protocol !== "http:" || !["localhost", "127.0.0.1"].includes(parsed.hostname) || parsed.username || parsed.password || parsed.search || parsed.hash || parsed.pathname !== "/") {
    throw new Error("This local extension supports http://localhost or http://127.0.0.1 with an optional port only.");
  }
  return parsed.origin;
}

export function apiPermissionOrigin(value) {
  const parsed = new URL(apiBase(value));
  return `${parsed.protocol}//${parsed.hostname}/*`;
}

export function scanUrl(value) {
  const raw = value.trim();
  let parsed;
  try { parsed = new URL(raw); } catch { throw new Error("Enter a complete URL starting with http:// or https://."); }
  if (!/^https?:$/.test(parsed.protocol) || !parsed.hostname || parsed.username || parsed.password || raw.length > 2048) {
    throw new Error("Use an HTTP or HTTPS URL up to 2,048 characters, without embedded credentials.");
  }
  return raw;
}

export function sanitizeAutoUrl(value) {
  const raw = scanUrl(value);
  const parsed = new URL(raw);
  const pathSegments = parsed.pathname.split("/").filter(Boolean);
  const secretRoute = /^(?:auth|confirm|invite|magic|oauth|password-reset|reset|session|token|verify)$/i;
  const secretValue = /^(?:eyJ[A-Za-z0-9_-]{20,}|[A-Fa-f0-9]{32,}|[A-Za-z0-9_-]{40,})$/;
  const hasSecretPath = pathSegments.some((segment, index) => {
    let decoded = segment;
    try { decoded = decodeURIComponent(segment); } catch { return true; }
    return /[^/@]+@[^/]+\.[^/]+/.test(decoded) ||
      (secretRoute.test(decoded) && pathSegments[index + 1] && pathSegments[index + 1].length > 12) ||
      secretValue.test(decoded);
  });
  if (hasSecretPath) {
    return { url: null, redacted: false, skipped: true, reason: "This path may contain a private token. Automatic scanning was skipped." };
  }
  // Preserve the original lexical features (case, escapes, trailing slash).
  // URL.href would rewrite them even when there is no private query to remove.
  const url = raw.split(/[?#]/, 1)[0];
  return { url, redacted: url !== raw, skipped: false, reason: null };
}

export async function requestUrlIdentity(base, fetcher = fetch) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 5000);
  try {
    const response = await fetcher(`${apiBase(base)}/api/url-engine`, {
      method: "GET", credentials: "omit", redirect: "error", cache: "no-store", signal: controller.signal,
    });
    if (!response.ok) return null;
    const info = await response.json();
    return info?.status === "ready" && info?.provider === "c3_url" &&
      typeof info.inference_fingerprint === "string" && /^[a-f0-9]{64}$/.test(info.inference_fingerprint)
      ? info.inference_fingerprint : null;
  } catch { return null; } // Unknown identity means fresh inference, never a stale safe result.
  finally { clearTimeout(timer); }
}

async function responseError(response) {
  const data = await response.json().catch(() => null);
  if (response.ok) return data;
  const detail = typeof data?.detail === "string" ? data.detail : ({
    401: "The API requires a valid sign-in. No token was sent by the extension.",
    413: "The email is too large to scan.",
    422: "The submitted data is not valid.",
    429: "Too many scans. Wait a minute and try again.",
    503: "The scanning service is not ready. Start the backend and model service.",
    504: "The model took too long. Try again shortly.",
  }[response.status] || `The scan failed (HTTP ${response.status}).`);
  throw new Error(detail);
}

export function readResult(value) {
  if (!value || typeof value !== "object" || typeof value.url !== "string" || typeof value.is_phishing !== "boolean" || !Number.isFinite(value.risk_score) || value.risk_score < 0 || value.risk_score > 1 || !value.details || typeof value.details !== "object" || Array.isArray(value.details)) {
    throw new Error("The server returned an unexpected result. Check that PhishDetect supports /api/v1/scan.");
  }
  if (value.result_label !== undefined &&
      (!["safe", "suspicious", "phishing", "malicious"].includes(value.result_label) ||
       value.is_phishing !== ["phishing", "malicious"].includes(value.result_label))) {
    throw new Error("The server returned inconsistent verdicts. Please retry the scan.");
  }
  if (value.details.provider === "c3_url") {
    const threshold = value.details.threshold;
    if (!Number.isFinite(threshold) || threshold <= 0 || threshold >= 1 ||
        value.is_phishing !== (value.risk_score >= threshold)) {
      throw new Error("The model score and decision threshold are inconsistent. Please retry the scan.");
    }
  }
  return value;
}

export function displayScore(score, threshold) {
  if (Number.isFinite(threshold) && score !== threshold) {
    for (let digits = 4; digits <= 15; digits++) {
      if (score.toFixed(digits) !== threshold.toFixed(digits)) return score.toFixed(digits);
    }
    return String(score);
  }
  return score.toFixed(4);
}

export async function requestScan(base, input, signal, fetcher = fetch) {
  const url = scanUrl(input);
  const response = await fetcher(`${apiBase(base)}/api/v1/scan`, {
    method: "POST", credentials: "omit", redirect: "error", cache: "no-store", signal,
    headers: { "Content-Type": "application/json", "X-Client-Source": "extension" },
    body: JSON.stringify({ url }),
  });
  const data = await responseError(response);
  const result = readResult(data);
  if (result.url !== url) throw new Error("The server returned a result for a different URL. Please retry the scan.");
  return result;
}

export function readEmailResult(value) {
  if (!value || typeof value !== "object" || value.scan_type !== "email" ||
      typeof value.scan_id !== "string" ||
      !["safe", "suspicious", "phishing", "malicious"].includes(value.result_label) ||
      !Number.isFinite(value.confidence_score) || value.confidence_score < 0 || value.confidence_score > 1 ||
      !["low", "medium", "high", "critical"].includes(value.risk_level) ||
      !value.analysis || typeof value.analysis !== "object" || Array.isArray(value.analysis) ||
      (value.analysis.provider !== "c3")) {
    throw new Error("The email scan API returned an unexpected result.");
  }
  if (value.guest_share_token !== undefined && typeof value.guest_share_token !== "string") {
    throw new Error("The email scan API returned an invalid share link.");
  }
  return value;
}

export async function requestEmailScan(base, email, signal, fetcher = fetch) {
  if (!email || typeof email !== "object" ||
      typeof email.subject !== "string" || email.subject.length > 998 ||
      typeof email.body !== "string" || !email.body.trim() || email.body.length > 100000 ||
      typeof email.sender !== "string" || email.sender.length > 998) {
    throw new Error("The open email is empty or exceeds the scan size limits.");
  }
  const response = await fetcher(`${apiBase(base)}/api/check-email`, {
    method: "POST", credentials: "omit", redirect: "error", cache: "no-store", signal,
    headers: { "Content-Type": "application/json", "X-Client-Source": "extension" },
    body: JSON.stringify({ subject: email.subject, body: email.body, sender: email.sender }),
  });
  return readEmailResult(await responseError(response));
}

export function webBase(value) {
  let parsed;
  try { parsed = new URL(value.trim()); } catch { throw new Error("Enter a local PhishDetect website address."); }
  if (parsed.protocol !== "http:" || !["localhost", "127.0.0.1"].includes(parsed.hostname) ||
      parsed.username || parsed.password || parsed.search || parsed.hash || parsed.pathname !== "/") {
    throw new Error("The website address must be a local http://localhost or http://127.0.0.1 origin.");
  }
  return parsed.origin;
}

export function sharedScanUrl(base, token) {
  const origin = webBase(base);
  if (typeof token !== "string" || token.length < 20) throw new Error("The website did not return a valid short-lived share link.");
  return `${origin}/shared-scan#${encodeURIComponent(token)}`;
}
