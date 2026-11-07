import { test, expect } from '@playwright/test';

// Fixed isolated origin: this suite creates synthetic accounts, never use the VPS/18000.
const origin = 'http://127.0.0.1:18010';
const mailpit = 'http://127.0.0.1:18025';
test.use({ baseURL: origin, channel: 'chrome', trace: 'off', viewport: { width: 1366, height: 900 } });

test.beforeEach(async ({ context }) => {
  await context.route('**/*', route => {
    const url = new URL(route.request().url());
    return [origin, mailpit].includes(url.origin) ? route.continue() : route.abort();
  });
});

test('real registration → SMTP/Mailpit → verify → login; token cannot be reused', async ({ page, request, context }) => {
  const name = `browser_${Date.now()}`;
  const email = `${name}@example.com`;
  const password = 'BrowserFixture123!';
  await page.goto('/register');
  await page.getByLabel('Tên người dùng', { exact: true }).fill(name);
  await page.getByLabel('Địa chỉ email', { exact: true }).fill(email);
  await page.getByLabel('Mật khẩu', { exact: true }).fill(password);
  await page.getByLabel('Xác nhận mật khẩu', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Hiện mật khẩu', exact: true }).click();
  await expect(page.locator('#register-password')).toHaveAttribute('type', 'text');
  await page.getByRole('button', { name: 'Ẩn mật khẩu', exact: true }).click();
  await page.getByRole('button', { name: 'Tạo tài khoản', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Kiểm tra email của bạn' })).toBeVisible();
  await expect(page.getByRole('button', { name: /Gửi lại sau/ })).toBeDisabled();
  await expect(page.getByText('Kích hoạt tài khoản demo')).toHaveCount(0);
  await page.screenshot({ path: 'test-results/auth-email-pending.png', fullPage: true });
  let id = '';
  await expect.poll(async () => {
    const response = await request.get(`${mailpit}/api/v1/search`, { params: { query: `to:${email}` } });
    const messages = (await response.json()).messages ?? [];
    id = messages[0]?.ID ?? '';
    return Boolean(id);
  }).toBe(true);
  const message = await (await request.get(`${mailpit}/api/v1/message/${id}`)).json();
  const link = String(message.Text).match(/http:\/\/127\.0\.0\.1:18010\/verify-email#token=[A-Za-z0-9_-]{43}/)?.[0];
  if (!link) throw new Error('Mailpit did not capture a verification link');
  const before = await request.post(`${origin}/api/auth/login`, { data: { email, password } });
  expect(before.status()).toBe(403);
  await page.goto('/login');
  await page.getByLabel('Email', { exact: true }).fill(email);
  await page.getByLabel('Mật khẩu', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('chưa xác minh email');
  await page.goto(link);
  await expect(page.getByRole('button', { name: 'Xác minh email', exact: true })).toBeVisible();
  expect(new URL(page.url()).hash).toBe('');
  await page.getByRole('button', { name: 'Xác minh email', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Xác minh email thành công' })).toBeVisible();
  await page.screenshot({ path: 'test-results/auth-email-success.png', fullPage: true });
  await page.getByRole('link', { name: 'Đến trang đăng nhập' }).click();
  await page.getByLabel('Email', { exact: true }).fill(email);
  await page.getByLabel('Mật khẩu', { exact: true }).fill('WrongSyntheticPassword123!');
  await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Email hoặc mật khẩu không đúng');
  await page.getByLabel('Mật khẩu', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click();
  await expect(page.getByRole('link', { name: 'Hồ sơ của tôi' })).toBeVisible();
  await page.goto(link);
  await page.getByRole('button', { name: 'Xác minh email', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('đã được sử dụng');
  // Exercise the real session API and storage event across two fresh tabs.
  await page.goto('/profile');
  await expect(page.getByRole('heading', { name: 'Hồ sơ cá nhân' })).toBeVisible();
  const refresh = await page.evaluate(() => localStorage.getItem('phishdetect_refresh_token'));
  const other = await context.newPage();
  await other.goto(origin + '/profile');
  await expect(other.getByRole('heading', { name: 'Hồ sơ cá nhân' })).toBeVisible();
  await page.getByRole('button', { name: 'Đăng xuất khỏi phiên này', exact: true }).click();
  await expect(page).toHaveURL(origin + '/login');
  await expect(other).toHaveURL(origin + '/login');
  const revoked = await request.post(`${origin}/api/auth/refresh`, { data: { refresh_token: refresh } });
  expect(revoked.status()).toBe(401);
  await other.close();
  await page.getByLabel('Email', { exact: true }).fill(email);
  await page.getByLabel('Mật khẩu', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click();
  await expect(page.getByRole('link', { name: 'Hồ sơ của tôi' })).toBeVisible();
  await page.goto('/profile');
  await page.getByRole('button', { name: 'Đăng xuất khỏi phiên này', exact: true }).click();
  await expect(page).toHaveURL(origin + '/login');
});

test('registration, pending, verification pages fit mobile/tablet/desktop and have no demo action', async ({ page }) => {
  for (const width of [360, 768, 1366]) {
    await page.setViewportSize({ width, height: 900 });
    for (const path of ['/register', '/verification-pending', '/verify-email']) {
      await page.goto(path);
      await expect(page.locator('form').first().or(page.getByRole('alert')).first()).toBeVisible();
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
      await expect(page.getByText('Kích hoạt tài khoản demo')).toHaveCount(0);
      await expect(page.getByText(/email được mô phỏng/)).toHaveCount(0);
      if (width === 360 && path === '/register') await page.screenshot({ path: 'test-results/auth-register-mobile.png', fullPage: true });
    }
  }
  await page.goto('/register');
  await page.screenshot({ path: 'test-results/auth-register-desktop.png', fullPage: true });
});

test('resend handles retry-after without sending while countdown is active (mock)', async ({ page }) => {
  let requests = 0;
  await page.route('**/api/auth/resend-verification', route => {
    requests++;
    return route.fulfill({ status: 429, headers: { 'Retry-After': '2' }, json: { detail: 'limited' } });
  });
  await page.goto('/verification-pending');
  await page.getByLabel('Email đăng ký').fill('fixture@example.com');
  await page.getByRole('button', { name: 'Gửi lại email xác minh', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('nhiều yêu cầu');
  await expect(page.getByRole('button', { name: /Gửi lại sau/ })).toBeDisabled();
  expect(requests).toBe(1);
  await expect(page.getByRole('button', { name: 'Gửi lại email xác minh', exact: true })).toBeEnabled({ timeout: 5000 });
});

test('password visibility and form navigation work with keyboard', async ({ page }) => {
  await page.goto('/register');
  await page.getByLabel('Tên người dùng', { exact: true }).focus();
  await page.keyboard.press('Tab');
  await expect(page.getByLabel('Địa chỉ email')).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.getByLabel('Mật khẩu', { exact: true })).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('button', { name: 'Hiện mật khẩu', exact: true })).toBeFocused();
  await page.keyboard.press('Space');
  await expect(page.getByLabel('Mật khẩu', { exact: true })).toHaveAttribute('type', 'text');
  await page.keyboard.press('Tab');
  await expect(page.getByLabel('Xác nhận mật khẩu', { exact: true })).toBeFocused();
});

test('SMTP failure never displays a sent-email claim (mock)', async ({ page }) => {
  await page.route('**/api/auth/register', route => route.fulfill({ status: 201, json: {
    email: 'fixture@example.com', delivery_status: 'failed', resend_after_seconds: 60,
  } }));
  await page.goto('/register');
  await page.getByLabel('Tên người dùng', { exact: true }).fill('fixture');
  await page.getByLabel('Địa chỉ email').fill('fixture@example.com');
  await page.getByLabel('Mật khẩu', { exact: true }).fill('FixturePass123!');
  await page.getByLabel('Xác nhận mật khẩu', { exact: true }).fill('FixturePass123!');
  await page.getByRole('button', { name: 'Tạo tài khoản', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Chưa gửi được email xác minh' })).toBeVisible();
  await expect(page.getByText('Dịch vụ gửi thư đã tiếp nhận email xác minh.', { exact: false })).toHaveCount(0);
});

test('verification error and loading states remain actionable (mock)', async ({ page }) => {
  let release!: () => void;
  const gate = new Promise<void>(resolve => { release = resolve; });
  await page.route('**/api/auth/verify-email', async route => {
    await gate;
    return route.fulfill({ status: 410, json: { detail: 'Liên kết đã hết hạn. Hãy yêu cầu gửi lại email xác minh.' } });
  });
  await page.goto('/verify-email#token=' + 'A'.repeat(43));
  await page.getByRole('button', { name: 'Xác minh email', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Đang xác minh…' })).toBeDisabled();
  release();
  await expect(page.getByRole('alert')).toContainText('hết hạn');
  await expect(page.getByRole('link', { name: 'Gửi lại email xác minh' })).toBeVisible();
});
