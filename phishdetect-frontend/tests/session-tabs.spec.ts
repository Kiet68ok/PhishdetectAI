import { test, expect, type BrowserContext } from '@playwright/test';

async function mockSession(context: BrowserContext) {
  await context.route('**/api/**', route => {
    const path = new URL(route.request().url()).pathname;
    if (!path.startsWith('/api/')) return route.continue();
    let json: unknown = {};
    if (path.endsWith('/refresh')) json = { access_token: 'tab-access' };
    else if (path.endsWith('/me')) json = { id: 'tab-user', email: 'tabs@example.com', username: 'Tab reviewer', status: 'active', role: 'user' };
    else if (path.endsWith('/logout')) return route.fulfill({ status: 204 });
    return route.fulfill({ json });
  });
  await context.route('**/health', route => route.fulfill({ json: { status: 'ok' } }));
}

test('logging out in one tab removes the account view from the other tab', async ({ page, context }) => {
  await mockSession(context);
  await page.goto('/login');
  await page.evaluate(() => localStorage.setItem('phishdetect_refresh_token', 'tab-refresh'));
  await page.goto('/profile');
  const other = await context.newPage();
  await other.goto('/profile');
  await expect(other.getByRole('button', { name: 'Đăng xuất', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Đăng xuất', exact: true }).click();
  await expect(page).toHaveURL(/\/login$/);
  await expect(other).toHaveURL(/\/login$/);
  await expect(other.getByRole('button', { name: 'Đăng nhập', exact: true })).toBeVisible();
});

test('a delayed session refresh cannot sign a tab back in after logout elsewhere', async ({ page, context }) => {
  await mockSession(context);
  let release!: () => void;
  const gate = new Promise<void>(resolve => { release = resolve; });
  let started!: () => void;
  const requested = new Promise<void>(resolve => { started = resolve; });
  await context.route('**/api/auth/refresh', async route => {
    started();
    await gate;
    await route.fulfill({ json: { access_token: 'late-access' } });
  });
  const other = await context.newPage();
  await other.goto('/login');
  await other.evaluate(() => localStorage.setItem('phishdetect_refresh_token', 'slow-refresh'));
  await page.goto('/profile');
  await requested;
  await other.evaluate(() => localStorage.removeItem('phishdetect_refresh_token'));
  release();
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole('button', { name: 'Đăng nhập', exact: true })).toBeVisible();
  expect(await page.evaluate(() => localStorage.getItem('phishdetect_refresh_token'))).toBeNull();
});

test('an old request returning 401 cannot revoke a new account session from another tab', async ({ page, context }) => {
  await mockSession(context);
  await context.route('**/api/auth/refresh', route => route.fulfill({ json: {
    access_token: route.request().postDataJSON().refresh_token === 'new-refresh' ? 'new-access' : 'old-access',
  } }));
  await context.route('**/api/auth/me', route => route.fulfill({ json: {
    id: 'tab-user', email: 'tabs@example.com', status: 'active', role: 'user',
    username: route.request().headers().authorization === 'Bearer new-access' ? 'New reviewer' : 'Old reviewer',
  } }));
  let release!: () => void;
  const gate = new Promise<void>(resolve => { release = resolve; });
  let started!: () => void;
  const requested = new Promise<void>(resolve => { started = resolve; });
  await context.route('**/api/history?*', async route => {
    if (route.request().headers().authorization === 'Bearer old-access') {
      started();
      await gate;
      return route.fulfill({ status: 401, json: { detail: 'Old session revoked' } });
    }
    return route.fulfill({ json: { items: [], total: 0, page: 1, page_size: 20 } });
  });
  const other = await context.newPage();
  await other.goto('/login');
  await other.evaluate(() => localStorage.setItem('phishdetect_refresh_token', 'old-refresh'));
  await page.goto('/history');
  await requested;
  await other.evaluate(() => localStorage.setItem('phishdetect_refresh_token', 'new-refresh'));
  try {
    await expect(page.getByText('Không có lượt quét phù hợp')).toBeVisible();
    const oldResponse = page.waitForResponse(r => r.url().includes('/api/history') && r.status() === 401);
    release();
    await oldResponse;
    await page.getByRole('link', { name: 'Hồ sơ của tôi', exact: true }).click();
    await expect(page.getByRole('main').getByText('New reviewer', { exact: true })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Đăng xuất', exact: true })).toBeVisible();
    expect(await page.evaluate(() => localStorage.getItem('phishdetect_refresh_token'))).toBe('new-refresh');
  } finally { release(); }
});

test('a slow logout does not erase a newer login stored by another tab', async ({ page, context }) => {
  await mockSession(context);
  let release!: () => void;
  const gate = new Promise<void>(resolve => { release = resolve; });
  let started!: () => void;
  const requested = new Promise<void>(resolve => { started = resolve; });
  await context.route('**/api/auth/logout', async route => {
    started();
    await gate;
    await route.fulfill({ status: 204 });
  });
  const other = await context.newPage();
  await other.goto('/login');
  await other.evaluate(() => localStorage.setItem('phishdetect_refresh_token', 'old-refresh'));
  await page.goto('/profile');
  await page.getByRole('button', { name: 'Đăng xuất', exact: true }).click();
  await requested;
  await other.evaluate(() => localStorage.setItem('phishdetect_refresh_token', 'new-refresh'));
  try {
    await expect(page.getByRole('button', { name: 'Đăng xuất', exact: true })).toBeVisible();
    const response = page.waitForResponse(r => r.url().endsWith('/api/auth/logout'));
    release();
    await response;
    await page.getByRole('link', { name: 'Hồ sơ của tôi', exact: true }).click();
    await expect(page.getByRole('button', { name: 'Đăng xuất', exact: true })).toBeVisible();
    expect(await page.evaluate(() => localStorage.getItem('phishdetect_refresh_token'))).toBe('new-refresh');
  } finally { release(); }
});
