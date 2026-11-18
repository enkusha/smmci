/**
 * e2e/specs/dashboard.spec.ts
 * Uses saved auth state. Mocks all API calls with page.route().
 */
import { test, expect } from '@playwright/test'

const WORKSPACE_ID = 'ws-1'

const mockWorkspace = { id: WORKSPACE_ID, name: 'Test Workspace', owner_id: 'u1', created_at: '2024-01-01', updated_at: '2024-01-01' }
const mockDashboard = { mentions: 1500, sentiment: 72, alerts: 2, engagement: 4.2, trend: [10, 20, 30, 25, 40, 35, 50] }
const mockSources = [
  { id: 's1', workspace_id: WORKSPACE_ID, platform: 'youtube', channel_url: 'https://youtube.com/@test', channel_name: 'Test Channel', channel_thumbnail: null, platform_channel_id: null, status: 'active', status_reason: null, ingest_interval_hours: 24, max_videos_per_run: 5, max_comments_per_video: 50, last_ingested_at: null, next_ingest_at: null, post_count: 10, comment_count: 200, created_at: '2024-01-01', updated_at: '2024-01-01' },
]
const mockAlerts = [
  { id: 'al1', workspace_id: WORKSPACE_ID, title: 'High negative sentiment', message: 'Spike detected on Test Channel', severity: 'high', status: 'new', created_at: '2024-01-01' },
]
const mockAnalytics = {
  topics: [{ name: 'pricing', share: 40, mentions: 600 }],
  sentiment_breakdown: [{ label: 'Positive', value: 60, color: 'green' }, { label: 'Neutral', value: 25, color: 'gray' }, { label: 'Negative', value: 15, color: 'red' }],
  trend: [{ label: 'Mon', value: 10 }, { label: 'Tue', value: 20 }, { label: 'Wed', value: 30 }, { label: 'Thu', value: 25 }, { label: 'Fri', value: 40 }, { label: 'Sat', value: 35 }, { label: 'Sun', value: 50 }],
  overview: {}, sources: [], aspects: [],
}

test.beforeEach(async ({ page }) => {
  await page.route('**/api/workspaces', async route => {
    if (route.request().method() === 'GET') {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify([mockWorkspace]) })
    } else {
      await route.continue()
    }
  })
  await page.route(`**/api/workspaces/${WORKSPACE_ID}/dashboard`, async route => {
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(mockDashboard) })
  })
  await page.route(`**/api/workspaces/${WORKSPACE_ID}/sources`, async route => {
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(mockSources) })
  })
  await page.route(`**/api/workspaces/${WORKSPACE_ID}/alerts`, async route => {
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(mockAlerts) })
  })
  await page.route(`**/api/workspaces/${WORKSPACE_ID}/analytics`, async route => {
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(mockAnalytics) })
  })
  await page.route(`**/api/workspaces/${WORKSPACE_ID}/summaries`, async route => {
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify([]) })
  })
  await page.route(`**/api/workspaces/${WORKSPACE_ID}/aspect-examples`, async route => {
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify([]) })
  })

  await page.goto('/dashboard')
  await expect(page.getByText('Test Workspace audience overview')).toBeVisible({ timeout: 10_000 })
})

test.describe('Dashboard metrics', () => {
  test('shows total comments', async ({ page }) => {
    await expect(page.getByText('1,500')).toBeVisible()
  })

  test('shows sentiment mix', async ({ page }) => {
    await expect(page.getByText('60% / 25% / 15%')).toBeVisible()
  })

  test('shows active alerts count', async ({ page }) => {
    await expect(page.getByText('2').first()).toBeVisible()
  })

  test('shows active sources ratio', async ({ page }) => {
    await expect(page.getByText('1/1')).toBeVisible()
  })
})

test.describe('Dashboard  sources panel', () => {
  test('shows source channel name', async ({ page }) => {
    await expect(page.getByText('Test Channel').first()).toBeVisible()
  })

  test('shows active badge on active source', async ({ page }) => {
    await expect(page.getByText('active').first()).toBeVisible()
  })

  test('shows no sources message when sources empty', async ({ page }) => {
    await page.route(`**/api/workspaces/${WORKSPACE_ID}/sources`, async route => {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify([]) })
    })
    await page.reload()
    await expect(page.getByText('No sources configured yet.')).toBeVisible({ timeout: 10_000 })
  })
})

test.describe('Dashboard  alerts panel', () => {
  test('shows alert title', async ({ page }) => {
    await expect(page.getByText('High negative sentiment')).toBeVisible()
  })

  test('shows alert message', async ({ page }) => {
    await expect(page.getByText('Spike detected on Test Channel')).toBeVisible()
  })

  test('shows no alerts message when alerts empty', async ({ page }) => {
    await page.route(`**/api/workspaces/${WORKSPACE_ID}/alerts`, async route => {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify([]) })
    })
    await page.reload()
    await expect(page.getByText('No active risks detected.')).toBeVisible({ timeout: 10_000 })
  })

  test('resolved alerts do not appear in active count', async ({ page }) => {
    await page.route(`**/api/workspaces/${WORKSPACE_ID}/alerts`, async route => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify([{ ...mockAlerts[0], status: 'resolved' }]),
      })
    })
    await page.reload()
    await expect(page.getByText('No active alerts')).toBeVisible({ timeout: 10_000 })
  })
})

test.describe('Dashboard  navigation', () => {
  test('manage sources link points to /sources', async ({ page }) => {
    await expect(page.getByRole('link', { name: 'Manage sources' })).toHaveAttribute('href', '/sources')
  })

  test('inspect comments link points to /comments', async ({ page }) => {
    await expect(page.getByRole('link', { name: 'Inspect comments' })).toHaveAttribute('href', '/comments')
  })

  test('review alerts link points to /alerts', async ({ page }) => {
    await expect(page.getByRole('link', { name: 'Review alerts' })).toHaveAttribute('href', '/alerts')
  })

  test('clicking manage sources navigates to sources page', async ({ page }) => {
    await page.route(`**/api/workspaces/${WORKSPACE_ID}/sources`, async route => {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(mockSources) })
    })
    await page.getByRole('link', { name: 'Manage sources' }).click()
    await expect(page).toHaveURL(/sources/)
  })
})

test.describe('Dashboard  error state', () => {
  test('shows error when dashboard API fails', async ({ page }) => {
    await page.route(`**/api/workspaces/${WORKSPACE_ID}/dashboard`, async route => {
      await route.fulfill({ status: 500, contentType: 'application/json', body: JSON.stringify({ detail: 'Internal server error' }) })
    })
    await page.reload()
    await expect(page.getByText('Internal server error')).toBeVisible({ timeout: 10_000 })
  })
})

test.describe('Dashboard  comment volume chart', () => {
  test('shows no volume message when all trend values are zero', async ({ page }) => {
    await page.route(`**/api/workspaces/${WORKSPACE_ID}/analytics`, async route => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ ...mockAnalytics, trend: [{ label: 'Mon', value: 0 }] }),
      })
    })
    await page.reload()
    await expect(page.getByText('No recent comment volume')).toBeVisible({ timeout: 10_000 })
  })
})
