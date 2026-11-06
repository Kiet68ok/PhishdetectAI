# PhishDetect browser extension

Chrome / Edge Manifest V3 extension for automatic URL and opt-in Gmail email protection. Manual URL scans remain available. The extension sends scan requests to the existing PhishDetect APIs; it does not modify models.

## Install locally

1. Start the root Docker stack (`docker compose up --build -d`) or the PhishDetect API, database, cache and configured C3 model service.
2. Open `chrome://extensions` (Chrome) or `edge://extensions` (Edge), enable **Developer mode**, choose **Load unpacked**, and select this existing `phishdetect-extension` folder.
3. Pin the extension and open its popup.
4. Configure the API and website origins if they differ from `http://127.0.0.1:18000`.
5. Enable **Auto URL Protection** or **Auto Email Protection (Gmail)** separately. Chrome displays an additional permission prompt for the chosen feature. Both are off by default.

## Automatic URL checks

- The extension notification and popup results are presented in Vietnamese with a report-style summary modeled on the website's verdict, score, decision context, evidence and API fields. The extension uses the API response directly; the website itself is unchanged.
- When enabled, a dynamically registered content script runs at `document_start` on permitted HTTP/HTTPS sites and shows a compact corner notification while the worker calls the existing URL API. It does not block navigation, cover the document, or prevent page interaction.
- Results use the API's actual classification, risk score, model, and supplied indicators. Legitimate notifications collapse automatically; suspicious, malicious, unknown and error states remain until closed or minimized. Missing result fields are omitted.
- Top-level navigation, tab activation and SPA route/fragment changes are monitored. Requests are debounced/deduplicated, superseded requests are aborted, and results are cached for five minutes in memory for the current service-worker lifetime. Query strings/fragments are stripped and token-like paths are skipped.
- The extension only sends HTTP(S) URLs. It removes query strings and fragments, and skips token-like or email-like path segments. If a link still contains private information in its path, leave automatic scanning off and use manual scan only after reviewing the URL.
- Gmail origin URL scans are skipped while Auto Email Scan is enabled; the notification then represents the open email analysis rather than a second page-URL result.
- Chrome's optional `tabs`, `webNavigation`, `scripting`, and HTTP/HTTPS host permissions enable URL protection. Granting site access permits URL visibility across those sites; disabling the feature unregisters the content script and removes its optional site permissions.

## Automatic Gmail email checks

- This feature is off by default and requests `scripting`, the declared optional host permission `https://mail.google.com/*`, and permission for the configured local PhishDetect API origin.
- On enable, a blocking confirmation describes that the **open email's** subject, sender, and readable body are sent to the configured PhishDetect API and C3 service. The backend stores submitted email text according to its configured retention policy. Do not enable this feature unless you consent to that data flow.
- The extension inspects only an open Gmail message; it does not enumerate inbox messages, drafts, or attachments. Quoted reply blocks are removed where Gmail marks them. The body must be readable and within the backend limit.
- Gmail is a single-page application. When the open-message route/DOM is detected, a non-blocking corner notification shows Scanning and then the actual API verdict. It never covers Gmail or intercepts the rest of the page. A single shared Shadow DOM notification is used to avoid overlapping URL/email cards.
- Enabling Gmail reports permission and content-script injection failures in the popup instead of silently marking protection active. If Chrome cannot inject into an already-open Gmail tab, review the displayed permission error and reload that Gmail tab.
- Email analysis uses Gmail's readable subject, sender, and visible body excerpt after removing quoted reply blocks where marked. It does not include raw MIME headers, attachments, or other original-message metadata; C3 results are limited to the request payload and fields returned by the backend.
- Only simultaneous requests for the same open email are deduplicated. Completed email predictions are not reused as an inference cache. The latest redacted display state is kept in `chrome.storage.session` without C3 text explanations; sensitive terms are returned to the current content script only for display and are not persisted or logged.
- Disable the toggle to stop monitoring and remove the Gmail optional permission. A message already sent to the backend may finish.

## API contracts and result links

- URL: `POST /api/v1/scan`, JSON `{"url":"https://example.com"}`, `X-Client-Source: extension`.
- Email: `POST /api/check-email`, JSON with `subject`, `body`, `sender`, `X-Client-Source: extension`. The backend applies its existing rate limits and C3 configuration. For extension requests only, the response includes the model-returned channel contributions, text terms and URL feature contributions; raw extracted email URLs are withheld. Requests omit cookies and send no account or model API tokens.
- 401, 413, 422, 429, 503, 504, timeout and offline outcomes remain explicit errors; the extension does not create fallback scores.
- Extension guest scans receive a signed, read-only share token that expires after 15 minutes. The popup opens `/shared-scan#<token>`; the frontend removes the token from the address bar and exchanges it in a POST body. The shared view omits the full URL, email text, sender and detailed explanations. Anyone possessing the short-lived link can view the limited scan summary until it expires.

## Privacy and configuration

**Future server deployment:** this version accepts localhost HTTP endpoints only. A public HTTPS API cannot be enabled by changing the popup address alone. HTTPS endpoint validation, optional permissions, CORS and consent need a separately reviewed change and real Chrome tests before server use. Continue using the current local workflow; see the [deployment preparation guide](../docs/DEPLOYMENT.md). This preparation does not change the manifest, scan logic or the data sent by the extension.

- The default API and website are `http://127.0.0.1:18000`. A separate development API often uses `http://127.0.0.1:8000`; configure the frontend website origin separately (for example `http://127.0.0.1:5173`).
- Use **Kiểm tra kết nối API** in the popup's connection settings to request the local API host permission when needed and verify both `/health` and `/api/email-engine`. A failed scan notification includes the API address it tried.
- The API and website address must use `http://localhost` or `http://127.0.0.1`. The extension stores these origins and the two opt-in toggles only. It does not store credentials or C3 keys.
- URL and email scans are guest scans. Email text is transmitted only after the explicit Gmail opt-in and opening a message; see the backend retention policy before enabling.
- Page HTML, password fields, cookies, attachments and browsing history are not collected. Automatic URL scans strip query/fragment data, but manual URL scans submit the exact reviewed URL.
- Incognito scans remain off unless the user explicitly enables PhishDetect in Chrome's extension **Allow in Incognito** setting. This extension does not enable that setting or request additional Incognito access.

## Tests

From the project root:

```powershell
node --test phishdetect-extension/tests/lib.test.mjs phishdetect-extension/tests/service-worker.test.mjs
node phishdetect-extension/tests/page-guard.browser.mjs
```

With the root stack, frontend dependencies and Playwright browser installed:

```powershell
node phishdetect-extension/tests/browser.audit.mjs
node phishdetect-extension/tests/popup.browser.mjs
node phishdetect-extension/tests/gmail-content.browser.mjs
```

After code changes, open the browser's extension management page and click **Reload** for PhishDetect. Confirm each requested optional permission in Chrome/Edge. If Gmail permission was previously requested before `https://mail.google.com/*` was declared, reload the extension and enable Gmail access again. The browser smoke tests mock Chrome permission prompts; they do not replace checking the real prompt and end-to-end behavior in the user's browser profile.
