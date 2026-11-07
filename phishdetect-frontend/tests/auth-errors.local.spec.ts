import { test, expect } from '@playwright/test';

const origin = 'http://127.0.0.1:18010';
test.use({ baseURL: origin, channel: 'chrome', trace: 'off' });

test.beforeEach(async ({ context }) => {
  await context.route('**/*', route => new URL(route.request().url()).origin === origin
    ? route.continue() : route.abort());
  await context.route('**/api/auth/google/status', route => route.fulfill({ json: { enabled: false } }));
});

for (const scenario of [
  { name: 'invalid credentials', status: 401, detail: 'Invalid email or password', message: 'Email hoặc mật khẩu không đúng.' },
  { name: 'pending verification', status: 403, detail: 'Account is pending', message: 'Tài khoản chưa xác minh email.' },
  { name: 'locked account', status: 403, detail: 'Account is locked', message: 'Tài khoản đã bị khóa.' },
  { name: 'disabled account', status: 403, detail: 'Account is disabled', message: 'Tài khoản đã bị vô hiệu hóa.' },
  { name: 'server failure without local setup advice', status: 500, detail: 'Internal Server Error', message: 'Dịch vụ xác thực tạm thời không khả dụng.' },
  { name: 'database failure without raw backend details', status: 503, detail: 'Database is temporarily unavailable. Please retry shortly.', message: 'Dịch vụ xác thực tạm thời không khả dụng.' },
]) {
  test(`login explains ${scenario.name} (mock response)`, async ({ page }) => {
    await page.route('**/api/auth/login', route => route.fulfill({ status: scenario.status, json: { detail: scenario.detail } }));
    await page.goto('/login');
    await page.getByLabel('Email', { exact: true }).fill('error-fixture@example.com');
    await page.getByLabel('Mật khẩu', { exact: true }).fill('SyntheticFixture123!');
    await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click();
    await expect(page.getByRole('alert')).toContainText(scenario.message);
    await expect(page.getByRole('alert')).not.toContainText(/localhost|FastAPI|Internal Server Error|Database/);
    await expect(page.getByRole('button', { name: 'Đăng nhập', exact: true })).toBeEnabled();
  });
}

test('network failure is distinct from invalid credentials (mock network)', async ({ page }) => {
  await page.route('**/api/auth/login', route => route.abort());
  await page.goto('/login');
  await page.getByLabel('Email', { exact: true }).fill('error-fixture@example.com');
  await page.getByLabel('Mật khẩu', { exact: true }).fill('SyntheticFixture123!');
  await page.getByRole('button', { name: 'Đăng nhập', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('kết nối');
  await expect(page.getByRole('alert')).not.toContainText('mật khẩu không đúng');
});
