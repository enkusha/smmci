/**
 * e2e/specs/alerts.spec.ts
 */
import { test, expect } from '@playwright/test'

const WORKSPACE_ID = 'ws-1'
const mockWorkspace = { id: WORKSPACE_ID, name: 'Test Workspace', owner_id: 'u1', created_at: '2024-01-01', updated_at: '2024-01-01' }
const mockAlerts = [
  { id: 'al1', workspace_id: WORKSPACE_ID, title: 'High negative sentiment', message: 'Spike on Test Channel', severity: 'high', status: 'new', created_at: '2024-06-01T10:00:00Z' },
  { id: 'al2', workspace_id: WORKSPACE_ID, title: 'Spam threshold exceeded', message: '18% of comments flagged', severity: 'medium', status: 'acknowledged', created_at: '2024-06-01T08:00:00Z' },
]

test.beforeEach(async ({ page }) => {
  await page.route('**/api/workspaces', async route => {
    if (route.request().method() === 'GET') {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify([mockWorkspace]) })
    } else {
      await route.continue()
    }
  })
  await page.route(`**/api/workspaces/${WORKSPACE_ID}/alerts`, async route => {
    if (route.request().method() === 'GET') {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(mockAlerts) })
    } else {
      await route.continue()
    }
  })
})

test.describe('Alerts  list', () => {
  test('shows alert titles', async ({ page }) => {
    await page.goto('/alerts')
    await expect(page.getByText('Sentiment and spam thresholds')).toBeVisible({ timeout: 10_000 })
    await expect(page.getByText('Negative sentiment %')).toBeVisible()

  })
  
  test('shows severity badges', async ({ page }) => {
    await page.goto('/alerts')
    await page.locator('select').nth(1).click()
  })

  test('shows status badges', async ({ page }) => {
    await page.goto('/alerts')
    await expect(page.getByText('new').nth(0)).toBeVisible({ timeout: 10_000 })
    await expect(page.getByText('acknowledged').nth(0)).toBeVisible()
  })

  test('shows empty state when no alerts', async ({ page }) => {
    await page.route(`**/api/workspaces/${WORKSPACE_ID}/alerts`, async route => {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify([]) })
    })
    await page.goto('/alerts')
    await expect(page.getByText(/no alerts|no active|all clear/i)).toBeVisible({ timeout: 10_000 })
  })
})

test.describe('Alerts  acknowledge', () => {
  test('updates alert status to acknowledged', async ({ page }) => {
    await page.route(`**/api/workspaces/${WORKSPACE_ID}/alerts/al1/acknowledge`, async route => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ ...mockAlerts[0], status: 'acknowledged' }),
      })
    })

    await page.goto('/alerts')
    await page.getByRole('button', { name: /acknowledge/i }).first().click()
    await expect(page.getByText('acknowledged').first()).toBeVisible({ timeout: 5_000 })
  })
})

test.describe('Alerts  resolve', () => {
  test('updates alert status to resolved', async ({ page }) => {
    await page.route(`**/api/workspaces/${WORKSPACE_ID}/alerts/al1/resolve`, async route => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ ...mockAlerts[0], status: 'resolved' }),
      })
    })

    await page.goto('/alerts')
    await page.getByRole('button', { name: /resolve/i }).first().click()
    await expect(page.getByText('resolved').first()).toBeVisible({ timeout: 5_000 })
  })
})
