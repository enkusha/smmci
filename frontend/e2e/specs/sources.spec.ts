/**
 * e2e/specs/sources.spec.ts
 */
import { test, expect } from '@playwright/test'

const WORKSPACE_ID = 'ws-1'
const mockWorkspace = { id: WORKSPACE_ID, name: 'Test Workspace', owner_id: 'u1', created_at: '2024-01-01', updated_at: '2024-01-01' }
const mockSource = { id: 's1', workspace_id: WORKSPACE_ID, platform: 'youtube', channel_url: 'https://youtube.com/@OpenAI', channel_name: 'OpenAI', channel_thumbnail: null, platform_channel_id: 'UCxxxxxxxx', status: 'active', status_reason: null, ingest_interval_hours: 24, max_videos_per_run: 5, max_comments_per_video: 50, last_ingested_at: '2024-06-01T10:00:00Z', next_ingest_at: '2024-06-02T10:00:00Z', post_count: 20, comment_count: 500, is_due: false, created_at: '2024-01-01', updated_at: '2024-01-01' }

test.beforeEach(async ({ page }) => {
  await page.route('**/api/workspaces', async route => {
    if (route.request().method() === 'GET') {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify([mockWorkspace]) })
    } else {
      await route.continue()
    }
  })
  await page.route(`**/api/workspaces/${WORKSPACE_ID}/sources`, async route => {
    if (route.request().method() === 'GET') {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify([mockSource]) })
    } else {
      await route.continue()
    }
  })

  await page.goto('/sources')
  await expect(page.getByRole('heading', { name: /connected sources/i })).toBeVisible({ timeout: 10_000 })
})

test.describe('Sources  page structure', () => {
  test('shows page heading', async ({ page }) => {
    await expect(page.getByText('Track every monitored channel and its ingestion cadence.')).toBeVisible()
  })

  test('shows add source button', async ({ page }) => {
    await expect(page.getByRole('button', { name: 'Add source' })).toBeVisible()
  })

  test('shows export list button', async ({ page }) => {
    await expect(page.getByRole('button', { name: 'Export list' })).toBeVisible()
  })

  test('shows stats cards', async ({ page }) => {
    await expect(page.getByText('Active').first()).toBeVisible()
    await expect(page.getByText('Ready to ingest').first()).toBeVisible()
    await expect(page.getByText('Coverage').first()).toBeVisible()
  })
})

test.describe('Sources  source list', () => {
  test('shows source channel name', async ({ page }) => {
    await expect(page.getByRole('cell', { name: 'OpenAI' }).first()).toBeVisible()
  })

  test('shows platform column', async ({ page }) => {
    await expect(page.getByRole('cell', { name: 'youtube' }).first()).toBeVisible()
  })

  test('shows active status badge', async ({ page }) => {
    await expect(page.getByText('active').first()).toBeVisible()
  })

  test('shows channel URL', async ({ page }) => {
    await expect(page.getByRole('cell', { name: 'https://youtube.com/@OpenAI' })).toBeVisible()
  })

  test('shows volume', async ({ page }) => {
    await expect(page.getByText('500 mentions')).toBeVisible()
  })

  test('shows run now button for active source', async ({ page }) => {
    await expect(page.getByRole('button', { name: 'Run now' })).toBeVisible()
  })

  test('shows remove button', async ({ page }) => {
    await expect(page.getByRole('button', { name: 'Remove' })).toBeVisible()
  })

  test('shows empty state when no sources', async ({ page }) => {
    await page.route(`**/api/workspaces/${WORKSPACE_ID}/sources`, async route => {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify([]) })
    })
    await page.reload()
    await expect(page.getByText('No sources yet')).toBeVisible({ timeout: 10_000 })
    await expect(page.getByRole('button', { name: 'Add first source' })).toBeVisible()
  })
})

test.describe('Sources  add source dialog', () => {
  test('opens dialog on Add source click', async ({ page }) => {
    await page.getByRole('button', { name: 'Add source' }).click()
    await expect(page.getByText('Add a monitored channel')).toBeVisible()
  })

  test('dialog has channel URL input', async ({ page }) => {
    await page.getByRole('button', { name: 'Add source' }).click()
    await expect(page.getByPlaceholder('https://www.youtube.com/@OpenAI')).toBeVisible()
  })

  test('dialog has polling cadence input', async ({ page }) => {
    await page.getByRole('button', { name: 'Add source' }).click()
    await expect(page.getByText('Polling cadence (hours)')).toBeVisible()
  })

  test('closes dialog on Cancel', async ({ page }) => {
    await page.getByRole('button', { name: 'Add source' }).click()
    await expect(page.getByText('Add a monitored channel')).toBeVisible()
    await page.getByRole('button', { name: 'Cancel' }).click()
    await expect(page.getByText('Add a monitored channel')).not.toBeVisible()
  })

  test('closes dialog on X button', async ({ page }) => {
    await page.getByRole('button', { name: 'Add source' }).click()
    await page.getByLabel('Close source form').click()
    await expect(page.getByText('Add a monitored channel')).not.toBeVisible()
  })

  test('shows form error when API rejects', async ({ page }) => {
    await page.route(`**/api/workspaces/${WORKSPACE_ID}/sources`, async route => {
      if (route.request().method() === 'POST') {
        await route.fulfill({ status: 400, contentType: 'application/json', body: JSON.stringify({ detail: 'Invalid channel URL.' }) })
      } else {
        await route.continue()
      }
    })

    await page.getByRole('button', { name: 'Add source' }).click()
    await page.getByPlaceholder('https://www.youtube.com/@OpenAI').fill('https://youtube.com/@BadChannel')
    await page.getByRole('button', { name: 'Add source', exact: true }).last().click()

    await expect(page.getByText('Invalid channel URL.')).toBeVisible({ timeout: 5_000 })
  })

  test('adds source and shows success notice', async ({ page }) => {
    const newSource = { ...mockSource, id: 's2', channel_name: 'New Channel', channel_url: 'https://youtube.com/@NewChannel' }

    await page.route(`**/api/workspaces/${WORKSPACE_ID}/sources`, async route => {
      if (route.request().method() === 'POST') {
        await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(newSource) })
      } else {
        await route.continue()
      }
    })

    await page.getByRole('button', { name: 'Add source' }).click()
    await page.getByPlaceholder('https://www.youtube.com/@OpenAI').fill('https://youtube.com/@NewChannel')
    await page.getByRole('button', { name: 'Add source', exact: true }).last().click()

    await expect(page.getByText(/Source added/i)).toBeVisible({ timeout: 5_000 })
    await expect(page.getByText('Add a monitored channel')).not.toBeVisible()
  })
})

test.describe('Sources  run ingestion', () => {
  test('run now button is disabled for non-active source', async ({ page }) => {
    await page.route(`**/api/workspaces/${WORKSPACE_ID}/sources`, async route => {
      await route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify([{ ...mockSource, status: 'error' }]),
      })
    })
    await page.reload()
    await expect(page.getByRole('button', { name: 'Run now' })).toBeDisabled({ timeout: 10_000 })
  })

  test('clicking run now shows queued notice', async ({ page }) => {
    await page.route(`**/api/workspaces/${WORKSPACE_ID}/sources/s1/ingest`, async route => {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ success: true, message: 'Queued', source_id: 's1' }) })
    })

    await page.getByRole('button', { name: 'Run now' }).click()
    await expect(page.getByText(/Source ingestion queued/i)).toBeVisible({ timeout: 5_000 })
  })

  test('shows error notice when ingestion fails', async ({ page }) => {
    await page.route(`**/api/workspaces/${WORKSPACE_ID}/sources/s1/ingest`, async route => {
      await route.fulfill({ status: 500, contentType: 'application/json', body: JSON.stringify({ detail: 'Ingestion failed.' }) })
    })

    await page.getByRole('button', { name: 'Run now' }).click()
    await expect(page.getByText('Ingestion failed.')).toBeVisible({ timeout: 5_000 })
  })
})

test.describe('Sources  remove source', () => {
  test('removes source from table on success', async ({ page }) => {
    await page.route(`**/api/workspaces/${WORKSPACE_ID}/sources/s1`, async route => {
      if (route.request().method() === 'DELETE') {
        await route.fulfill({ status: 200, contentType: 'application/json', body: '{}' })
      } else {
        await route.continue()
      }
    })

    await page.getByRole('button', { name: 'Remove' }).click()
    await expect(page.getByText('Source removed.')).toBeVisible({ timeout: 5_000 })
    await expect(page.getByRole('cell', { name: 'OpenAI' })).not.toBeVisible()
  })

  test('shows error when remove fails', async ({ page }) => {
    await page.route(`**/api/workspaces/${WORKSPACE_ID}/sources/s1`, async route => {
      if (route.request().method() === 'DELETE') {
        await route.fulfill({ status: 500, contentType: 'application/json', body: JSON.stringify({ detail: 'Cannot remove source.' }) })
      } else {
        await route.continue()
      }
    })

    await page.getByRole('button', { name: 'Remove' }).click()
    await expect(page.getByText('Cannot remove source.')).toBeVisible({ timeout: 5_000 })
  })
})
