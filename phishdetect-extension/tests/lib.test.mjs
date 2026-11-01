import test from "node:test";
import assert from "node:assert/strict";
import {
  DEFAULT_API, apiBase, apiPermissionOrigin, scanUrl, sanitizeAutoUrl, readResult, requestScan, displayScore,
  requestEmailScan, readEmailResult, webBase, sharedScanUrl, requestUrlIdentity,
} from "../lib.mjs";

test("settings cannot transmit scanned URLs to an unapproved remote host", () => {
  assert.equal(DEFAULT_API, "http://127.0.0.1:18000");
  assert.equal(apiBase("http://localhost:8000/"), "http://localhost:8000");
  assert.equal(apiBase("http://127.0.0.1:8100"), "http://127.0.0.1:8100");
  assert.equal(apiPermissionOrigin("http://127.0.0.1:18000"), "http://127.0.0.1/*");
  assert.equal(apiPermissionOrigin("http://localhost:8000"), "http://localhost/*");
  for (const bad of ["https://example.com", "http://localhost.evil.test", "http://user:secret@localhost", "http://localhost/path", "http://localhost?key=secret", "file:///tmp"]) assert.throws(() => apiBase(bad));
});
test("browser-internal schemes and credential-bearing URLs are rejected", () => {
  for (const bad of ["chrome://extensions", "edge://settings", "javascript:alert(1)", "file:///private", "https://user:password@example.com", "missing-scheme.test", `https://example.com/${"x".repeat(2048)}`]) assert.throws(() => scanUrl(bad));
  assert.equal(scanUrl(" https://example.com/?q=%3Cscript%3E "), "https://example.com/?q=%3Cscript%3E");
});
test("malformed predictions cannot look like successful safe results", () => {
  const valid = { url: "https://example.com", is_phishing: false, risk_score: 0.1, details: {} };
  assert.deepEqual(readResult(valid), valid);
  for (const risk_score of [NaN, Infinity, -1, 1.01, "0.1", null]) assert.throws(() => readResult({ ...valid, risk_score }));
  assert.throws(() => readResult({ ...valid, is_phishing: "false" }));
  assert.throws(() => readResult({ ...valid, details: null }));
});
test("scan sends only the reviewed URL, no cookies, tokens, or redirects", async () => {
  const expected = { url: "https://example.com", is_phishing: false, risk_score: 0.1, details: {} };
  const actual = await requestScan(DEFAULT_API, expected.url, undefined, async (url, options) => {
    assert.equal(url, "http://127.0.0.1:18000/api/v1/scan");
    assert.equal(options.credentials, "omit"); assert.equal(options.redirect, "error");
    assert.deepEqual(JSON.parse(options.body), { url: expected.url });
    assert.deepEqual(Object.keys(options.headers).sort(), ["Content-Type", "X-Client-Source"]);
    return { ok: true, json: async () => expected };
  });
  assert.deepEqual(actual, expected);
});
test("busy, invalid, disconnected and malformed responses remain errors", async () => {
  for (const status of [422, 429, 503, 504]) await assert.rejects(requestScan("http://localhost:8000", "https://example.com", undefined, async () => ({ ok: false, status, json: async () => ({}) })));
  await assert.rejects(requestScan("http://localhost:8000", "https://example.com", undefined, async () => ({ ok: true, json: async () => ({ error: "not ready" }) })));
});

test("contradictory verdicts and non-object details are rejected", () => {
  const valid = { url: "https://example.com", is_phishing: false, risk_score: .1, result_label: "safe", details: {} };
  for (const update of [{ result_label: "unknown" }, { is_phishing: true }, { details: [] },
    { details: { provider: "c3_url", threshold: .05 } }]) {
    assert.throws(() => readResult({ ...valid, ...update }));
  }
});

test("a response for a different URL is not presented as this scan", async () => {
  await assert.rejects(requestScan(DEFAULT_API, "https://example.com/current", undefined, async () => ({
    ok: true, json: async () => ({ url: "https://example.com/other", is_phishing: false, risk_score: .1, details: {} }),
  })));
});

test("scores around the threshold remain distinguishable in the popup", () => {
  for (const score of [.49999998, .50000001, .5 - Number.EPSILON]) {
    const rendered = displayScore(score, .5);
    assert.notEqual(rendered, displayScore(.5, score));
    assert.equal(Number(rendered) >= .5, score >= .5);
  }
  assert.equal(displayScore(.8372, .5), '0.8372');
});

test("automatic URL scans redact query and fragment data and skip token-like paths", () => {
  assert.deepEqual(sanitizeAutoUrl("https://example.com/account?email=user%40example.com#session=private"), {
    url: "https://example.com/account", redacted: true, skipped: false, reason: null,
  });
  assert.equal(sanitizeAutoUrl("https://example.com/verify/eyJ123456789012345678901234").skipped, true);
  assert.equal(sanitizeAutoUrl("https://example.com/auth/very-long-private-token-value").skipped, true);
  assert.throws(() => sanitizeAutoUrl("chrome://settings"));
});

test("automatic redaction preserves case, escaping and the original trailing slash", () => {
  for (const input of ["https://example.com", "https://EXAMPLE.com/aAaA", "https://example.com/%2fPath"])
    assert.equal(sanitizeAutoUrl(input + "?token=private#top").url, input);
  assert.equal(sanitizeAutoUrl("https://example.com").redacted, false);
  assert.equal(sanitizeAutoUrl("https://example.com?").redacted, true);
  assert.equal(sanitizeAutoUrl("https://wikipedia.org/#top").url, "https://wikipedia.org/");
  assert.equal(sanitizeAutoUrl("https://fpt.edu.vn/?x=1").url, "https://fpt.edu.vn/");
});

test("auto URL transport sends only the disclosed URL and preserves the returned score", async () => {
  const input = "https://EXAMPLE.test/%2fPath?private=fixture#fragment";
  const sanitized = sanitizeAutoUrl(input);
  const response = { url: sanitized.url, is_phishing: true, risk_score: .8123456789,
    result_label: "phishing", details: { provider: "c3_url", threshold: .5 } };
  const result = await requestScan(DEFAULT_API, sanitized.url, undefined, async (url, options) => {
    assert.deepEqual(JSON.parse(options.body), { url: "https://EXAMPLE.test/%2fPath" });
    assert.doesNotMatch(options.body, /private|fixture|fragment/);
    return { ok: true, json: async () => response };
  });
  assert.equal(sanitized.redacted, true);
  assert.deepEqual(result, response);
});

test("URL identity lookup never accepts an unavailable or unidentified engine", async () => {
  for (const info of [{}, {status: "unavailable"}, {status: "ready", provider: "c3_url", inference_fingerprint: "bad"}])
    assert.equal(await requestUrlIdentity(DEFAULT_API, async () => ({ok: true, json: async () => info})), null);
  assert.equal(await requestUrlIdentity(DEFAULT_API, async () => {throw new Error("offline");}), null);
  const identity = "b".repeat(64);
  assert.equal(await requestUrlIdentity(DEFAULT_API, async (url, options) => {
    assert.equal(url, DEFAULT_API + "/api/url-engine");
    assert.equal(options.credentials, "omit");assert.equal(options.cache, "no-store");
    return {ok: true, json: async () => ({status: "ready", provider: "c3_url", inference_fingerprint: identity})};
  }), identity);
});

test("email requests send only the open email fields without cookies or auth", async () => {
  const email = { subject: "Verify account", body: "Please verify your account.", sender: "notify@example.com" };
  const result = {
    scan_id: "scan-123", scan_type: "email", result_label: "suspicious",
    confidence_score: 0.61, risk_level: "medium", model_version: "c3:c3-ft:seed0-v2",
    processing_time_ms: 42, created_at: "2026-10-12T00:00:00Z",
    analysis: { provider: "c3", zone: 1, has_header: false }, guest_share_token: "short-lived-share-token",
  };
  const actual = await requestEmailScan(DEFAULT_API, email, undefined, async (url, options) => {
    assert.equal(url, "http://127.0.0.1:18000/api/check-email");
    assert.equal(options.credentials, "omit");
    assert.equal(options.redirect, "error");
    assert.deepEqual(JSON.parse(options.body), email);
    assert.deepEqual(Object.keys(options.headers).sort(), ["Content-Type", "X-Client-Source"]);
    return { ok: true, json: async () => result };
  });
  assert.deepEqual(actual, result);
  assert.equal(actual.analysis.has_header, false, "A subject is not proof that original headers were provided.");
  assert.throws(() => readEmailResult({ ...result, result_label: "other" }));
  assert.throws(() => readEmailResult({ ...result, analysis: { provider: "mock" } }));
  await assert.rejects(requestEmailScan(DEFAULT_API, email, undefined, async () => ({
    ok: false, status: 429, json: async () => ({}),
  })), /Too many scans/);
});

test("shared result links use a local website origin and fragment token", () => {
  const token = "signed.token." + "x".repeat(48);
  assert.equal(sharedScanUrl("http://127.0.0.1:18000", token),
    `http://127.0.0.1:18000/shared-scan#${token}`);
  assert.throws(() => webBase("https://example.com"));
  assert.throws(() => sharedScanUrl(DEFAULT_API, "short"));
});
