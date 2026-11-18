/**
 * e2e/fixtures/auth.setup.ts
 * Runs once before all tests.
 */
import { test as setup, expect } from '@playwright/test'

const TEST_EMAIL = 'desk@gmail.com'
const TEST_PASSWORD = 'Vq^&esqN!Y7Xc6_'

setup('authenticate', async ({ page }) => {
  await page.goto('/login')

  // Fill email
  await page.getByPlaceholder('you@example.com').fill(TEST_EMAIL)

  // Fill password
  await page
    .locator('input[type="password"], input[type="text"]')
    .nth(0)
    .fill(TEST_PASSWORD)

  // Click sign in button
  await page.getByRole('button', { name: /sign in/i }).click()

  // Wait for redirect
  await expect(page).toHaveURL(/dashboard/, {
    timeout: 15000,
  })

  // Save authenticated session
  await page.context().storageState({
    path: 'e2e/fixtures/.auth.json',
  })
})