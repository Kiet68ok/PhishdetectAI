// Real unpacked extension + local API integration. Requires frontend npm install.
import { chromium, expect } from '../../phishdetect-frontend/node_modules/@playwright/test/index.mjs';
import { mkdtemp, mkdir, readFile, writeFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { tmpdir } from 'node:os';
import { fileURLToPath } from 'node:url';

const extension = fileURLToPath(new URL('../', import.meta.url));
const output = resolve(extension, '../test-results/extension-audit');
await mkdir(output, { recursive: true });
const profile = await mkdtemp(resolve(tmpdir(), 'phishdetect-extension-audit-'));
const context = await chromium.launchPersistentContext(profile, {
  channel: 'chromium', headless: true, viewport: { width: 390, height: 844 },
  args: [`--disable-extensions-except=${extension}`, `--load-extension=${extension}`],
});
const scanIds = JSON.parse(await readFile(resolve(output, 'created-scans.json'), 'utf8').catch(() => '[]'));
try {
  const manager = await context.newPage();
  await manager.goto('chrome://extensions');
  const extensions = await manager.evaluate(() => chrome.developerPrivate.getExtensionsInfo({ includeDisabled: true, includeTerminated: true }));
  const installed = extensions.find(item => item.name.startsWith('PhishDetect'));
  if (!installed) throw new Error('Unpacked PhishDetect extension was not loaded');
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(`chrome-extension://${installed.id}/popup.html`);
  await expect(page.locator('#api')).toHaveValue('http://127.0.0.1:18000');
  const url = `https://example.com/extension-audit-${Date.now()}`;
  await page.locator('.manual-scan summary').click();
  await page.locator('#url').fill(url);
  const responsePromise = page.waitForResponse(r => r.url().endsWith('/api/v1/scan'));
  await page.locator('#scan').click();
  const response = await responsePromise;
  expect(response.status()).toBe(200);
  const result = await response.json();
  scanIds.push(result.scan_id);
  expect(result.url).toBe(url);
  expect(result.details.provider).toBe('c3_url');
  await expect(page.locator('#result')).toBeVisible();
  await expect(page.locator('#explanation')).toBeVisible();
  await expect(page.locator('#score')).toHaveText(result.risk_score.toFixed(4));
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: resolve(output, 'real-model-result.png'), fullPage: true });

  // Synthetic edge responses below exercise validation/display, not model quality.
  await page.route('**/api/v1/scan', route => route.fulfill({ json: {
    ...result, is_phishing: true, result_label: 'safe',
  } }));
  await page.locator('#scan').click();
  await expect(page.locator('#error')).toContainText('inconsistent verdicts');
  await expect(page.locator('#result')).toBeHidden();
  await page.unroute('**/api/v1/scan');
  await page.route('**/api/v1/scan', route => route.fulfill({ json: {
    ...result, is_phishing: false, result_label: 'safe', risk_score: .49999998,
    details: { ...result.details, threshold: .5 },
  } }));
  await page.locator('#scan').click();
  await expect(page.locator('#score')).toHaveText('0.49999998');
  await expect(page.locator('#verdict')).toHaveText('Không phát hiện mối đe dọa');
  await page.unroute('**/api/v1/scan');

  await page.locator('#url').fill('chrome://settings');
  await page.locator('#scan').click();
  await expect(page.locator('#error')).toContainText('URL đầy đủ');
  await expect(page.locator('#result')).toBeHidden();
  await page.locator('.settings summary').click();
  await page.locator('#api').fill('https://example.com');
  await page.locator('#settings-form button').click();
  await expect(page.locator('#error')).toContainText('localhost hoặc 127');
  await page.locator('#api').fill('http://127.0.0.1:1');
  await page.locator('#settings-form button').click();
  await page.reload();
  await expect(page.locator('#api')).toHaveValue('http://127.0.0.1:1');
  await page.locator('.manual-scan summary').click();
  await page.locator('#url').fill(url);
  await page.locator('#scan').click();
  await expect(page.locator('#error')).toContainText('Không thể kết nối PhishDetect API');
  await expect(page.locator('#result')).toBeHidden();
  expect(errors).toEqual([]);
  console.log('PASS: unpacked Chromium extension; real C3 scan, TreeSHAP display, invalid URL, remote-host rejection, saved settings, disconnected API, contradictory response rejection and near-threshold display.');
} finally {
  await writeFile(resolve(output, 'created-scans.json'), JSON.stringify(scanIds));
  await context.close();
}
