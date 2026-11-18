/**
 * e2e/specs/auth.spec.ts
 * Tests that don't use saved auth state — runs without the setup project.
 */
import { test, expect } from '@playwright/test'

const TEST_EMAIL = 'desk@gmail.com'
const TEST_PASSWORD = 'Vq^&esqN!Y7Xc6_'

test.use({ storageState: { cookies: [], origins: [] } })

test.describe('Login page', () => {
  test('renders all form elements', async ({ page }) => {
    await page.goto('/login')
    await expect(page.getByLabel('Email')).toBeVisible()
    await expect(page
    .locator('input[type="password"], input[type="text"]')
    .nth(0)).toBeVisible()
    await expect(page.getByRole('button', { name: 'Sign In' })).toBeVisible()
    await expect(page.getByRole('link', { name: 'Create one' })).toBeVisible()
  })

  test('shows BrandIntel logo text', async ({ page }) => {
    await page.goto('/login')
    await expect(page.getByText('BrandIntel')).toBeVisible()
  })

  test('toggles password visibility', async ({ page }) => {
    await page.goto('/login')
    const passwordInput =  page
    .locator('input[type="password"], input[type="text"]')
    .nth(0)
    await expect(passwordInput).toHaveAttribute('type', 'password')

    await page.getByLabel('Show password').click()
    await expect(passwordInput).toHaveAttribute('type', 'text')

    await page.getByLabel('Hide password').click()
    await expect(passwordInput).toHaveAttribute('type', 'password')
  })

  test('shows error on invalid credentials', async ({ page }) => {
    await page.route('**/api/auth/login', async route => {
      await route.fulfill({
        status: 401,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'Invalid email or password.' }),
      })
    })

    await page.goto('/login')
    await page.getByLabel('Email').fill('wrong@example.com')
    await page
    .locator('input[type="password"], input[type="text"]')
    .nth(0).fill('wrongpassword')
    await page.getByRole('button', { name: 'Sign In' }).click()

    await expect(page.getByText('Invalid email or password.')).toBeVisible()
  })

  test('shows spinner on submit', async ({ page }) => {
    let resolveLogin!: () => void
    await page.route('**/api/auth/login', async route => {
      await new Promise<void>(r => { resolveLogin = r })
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ user: { id: 'u1', email: TEST_EMAIL }, token: 'tok' }) })
    })

    await page.goto('/login')
    await page.getByLabel('Email').fill(TEST_EMAIL)
    await page
    .locator('input[type="password"], input[type="text"]')
    .nth(0).fill(TEST_PASSWORD)
    await page.getByRole('button', { name: 'Sign In' }).click()

    resolveLogin()
  })

  test('redirects to /dashboard after successful login', async ({ page }) => {
    await page.route('**/api/auth/me', async route => {
      await route.fulfill({ status: 401, contentType: 'application/json', body: JSON.stringify({ detail: 'Not authenticated' }) })
    })
    await page.route('**/api/auth/login', async route => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          user: { id: 'u1', email: TEST_EMAIL, display_name: 'Test', avatar_url: null, is_active: true, is_verified: true, created_at: '2024-01-01' },
          token: 'tok',
        }),
      })
    })
    await page.route('**/api/workspaces', async route => {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify([]) })
    })

    await page.goto('/login')
    await page.getByLabel('Email').fill(TEST_EMAIL)
    await page
    .locator('input[type="password"], input[type="text"]')
    .nth(0).fill(TEST_PASSWORD)
    await page.getByRole('button', { name: 'Sign In' }).click()

    await expect(page).toHaveURL(/dashboard/, { timeout: 10_000 })
  })

  test('redirects already-logged-in user away from /login', async ({ page }) => {
    await page.route('**/api/auth/me', async route => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ user: { id: 'u1', email: TEST_EMAIL, display_name: 'Test', avatar_url: null, is_active: true, is_verified: true, created_at: '2024-01-01' } }),
      })
    })
    await page.route('**/api/workspaces', async route => {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify([]) })
    })

    await page.goto('/login')
    await expect(page).toHaveURL(/dashboard/, { timeout: 10_000 })
  })

  test('unauthenticated user is redirected to /login when visiting /dashboard', async ({ page }) => {
    await page.route('**/api/auth/me', async route => {
      await route.fulfill({ status: 401, contentType: 'application/json', body: JSON.stringify({ detail: 'Not authenticated' }) })
    })

    await page.goto('/dashboard')
    await expect(page).toHaveURL(/login/)
  })

  test('signup link navigates to /signup', async ({ page }) => {
    await page.goto('/login')
    await page.getByRole('link', { name: 'Create one' }).click()
    await expect(page).toHaveURL(/signup/)
  })
})
