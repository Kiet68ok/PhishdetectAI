import { test, expect, type Page } from '@playwright/test';

// Real Chrome, local UI only. Tests marked mock never contact Google or create real Google sessions.
const origin = 'http://127.0.0.1:18010';
test.use({ baseURL: origin, channel: 'chrome', trace: 'off', viewport: { width: 1366, height: 900 } });
const user = { id: '00000000-0000-4000-8000-000000000001', email: 'browser-fixture@example.com',
  username: 'Browser fixture', role: 'user', status: 'active', created_at: '2026-11-03T00:00:00Z', has_password: false };
const tokens = { access_token: 'browser-mock-access', refresh_token: 'browser-mock-refresh', token_type: 'bearer', expires_in_hours: 24 };

test.beforeEach(async ({ context }) => {
  await context.route('**/*', route => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
});

async function mockAuth(page: Page, password = false, linked = true) {
  await page.route('**/api/auth/google/status', route => route.fulfill({ json: { enabled: true } }));
  await page.route('**/api/auth/refresh', route => route.fulfill({ json: tokens }));
  await page.route('**/api/auth/me', route => route.fulfill({ json: { ...user, has_password: password } }));
  await page.route('**/api/auth/google/linked', route => route.fulfill({ json: { enabled: true, linked, has_password: password } }));
}

test('unconfigured Google Login is truthful and cannot start (mock configuration)', async ({ page }) => {
  await page.route('**/api/auth/google/status', route => route.fulfill({ json: { enabled: false } }));
  await page.goto('/login');
  await expect(page.getByRole('button', { name: 'Tiếp tục với Google' })).toBeDisabled();
  await expect(page.getByText(/Google Login chưa được cấu hình/)).toBeVisible();
});

test('generated Google usernames have a readable display without changing identity (mock session)', async ({ page }) => {
  await mockAuth(page);
  const generated = 'google_' + 'a'.repeat(32);
  await page.route('**/api/auth/me', route => route.fulfill({ json: { ...user, username: generated } }));
  await page.addInitScript(() => localStorage.setItem('phishdetect_refresh_token', 'browser-mock-refresh'));
  await page.goto('/profile');
  const name = page.locator('dl > div').filter({ hasText: 'Tên hiển thị' });
  await expect(name).toContainText('browser-fixture');
  await expect(page.getByText(generated, { exact: true })).toHaveCount(0);
  await expect(page.locator('dl')).toContainText(user.id);
  await expect(page.locator('dl')).toContainText(user.email);
  for (const width of [360, 768, 1680]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  }
});

test('password account keeps its chosen username (mock session)', async ({ page }) => {
  await mockAuth(page, true, false);
  await page.addInitScript(() => localStorage.setItem('phishdetect_refresh_token', 'browser-mock-refresh'));
  await page.goto('/profile');
  await expect(page.locator('dl > div').filter({ hasText: 'Tên hiển thị' })).toContainText(user.username);
});

test('Google buttons fit desktop/mobile and support keyboard (mock configuration)', async ({ page }) => {
  await mockAuth(page);
  for (const width of [360, 768, 1366]) {
    await page.setViewportSize({ width, height: 900 });
    for (const path of ['/login', '/register']) {
      await page.goto(path);
      const button = page.getByRole('button', { name: path === '/login' ? 'Tiếp tục với Google' : 'Đăng ký với Google' });
      await expect(button).toBeEnabled();
      await button.focus(); await expect(button).toBeFocused();
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      await page.screenshot({ path: `test-results/google-${path.slice(1)}-${width}.png`, fullPage: true });
    }
  }
});

test('start loading and cancellation keep password form usable (mock provider)', async ({ page }) => {
  await mockAuth(page);
  let finish!: () => void;
  const gate = new Promise<void>(resolve => { finish = resolve; });
  await page.route('**/api/auth/google/start', async route => {
    expect(route.request().postDataJSON()).toEqual({ next: '/' });
    await gate;
    await route.fulfill({ json: { authorization_url: origin + '/auth/google/complete?error=cancelled' } });
  });
  await page.goto('/login');
  await page.getByRole('button', { name: 'Tiếp tục với Google' }).focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('button', { name: 'Đang chuyển đến Google…' })).toBeDisabled();
  finish();
  await expect(page.getByRole('alert')).toContainText('đã hủy');
  await page.getByRole('link', { name: 'Về đăng nhập' }).click();
  await expect(page.getByLabel('Mật khẩu', { exact: true })).toBeVisible();
});

test('callback consumes completion once and displays Google-only Profile (mock session)', async ({ page }) => {
  await mockAuth(page);
  let calls = 0;
  await page.route('**/api/auth/google/complete', route => {
    calls++;
    return route.fulfill({ json: { ...tokens, linked: false, next: '/profile' } });
  });
  await page.goto('/auth/google/complete');
  await expect(page.getByRole('heading', { name: 'Hồ sơ cá nhân' })).toBeVisible();
  expect(calls).toBe(1);
  expect(page.url()).toBe(origin + '/profile');
  expect(page.url()).not.toContain('token');
  await expect(page.getByText('Đã liên kết', { exact: true })).toBeVisible();
  await expect(page.getByText(/không có mật khẩu PhishDetect/)).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Đổi mật khẩu' })).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Hồ sơ cá nhân' })).toBeVisible();
  expect(calls).toBe(1);
  await page.screenshot({ path: 'test-results/google-profile-linked.png', fullPage: true });
});

test('existing account must reauthenticate to link Google (mock account)', async ({ page }) => {
  await mockAuth(page, true, false);
  await page.addInitScript(() => localStorage.setItem('phishdetect_refresh_token', 'browser-mock-refresh'));
  let calls = 0;
  await page.route('**/api/auth/google/link/start', route => {
    calls++;
    expect(route.request().postDataJSON()).toEqual({ current_password: 'FixturePassword123!' });
    return route.fulfill({ status: 400, json: { detail: 'Mật khẩu hiện tại không đúng.' } });
  });
  await page.goto('/profile');
  await expect(page.getByRole('heading', { name: 'Đổi mật khẩu' })).toBeVisible();
  const link = page.getByRole('button', { name: 'Liên kết Google', exact: true });
  await link.click(); expect(calls).toBe(0);
  await page.getByLabel('Xác nhận mật khẩu hiện tại', { exact: true }).fill('FixturePassword123!');
  await link.click();
  await expect(page.getByRole('alert')).toContainText('Mật khẩu hiện tại không đúng');
  await expect(page.getByLabel('Xác nhận mật khẩu hiện tại', { exact: true })).toHaveValue('');
  for (const width of [360, 768, 1366]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  }
  await page.screenshot({ path: 'test-results/google-profile-link.png', fullPage: true });
});

test('email collision and expired callback show recovery without fake success (mock callback)', async ({ page }) => {
  await mockAuth(page);
  await page.goto('/auth/google/complete?error=email_exists');
  await expect(page.getByRole('alert')).toContainText('đăng nhập bằng mật khẩu');
  await page.route('**/api/auth/google/complete', route => route.fulfill({ status: 400, json: { code: 'expired' } }));
  await page.goto('/auth/google/complete');
  await expect(page.getByRole('alert')).toContainText('không thể hoàn tất');
  await expect(page.getByRole('link', { name: 'Về đăng nhập' })).toBeVisible();
});

test('Google start network failure is recoverable (mock network)', async ({ page }) => {
  await mockAuth(page);
  await page.route('**/api/auth/google/start', route => route.abort('failed'));
  await page.goto('/register');
  await page.getByRole('button', { name: 'Đăng ký với Google' }).click();
  await expect(page.getByRole('alert')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Đăng ký với Google' })).toBeEnabled();
});
