/**
 * e2e/specs/workspace.spec.ts
 * Uses saved auth state. Mocks all API calls with page.route().
 */
import { test, expect } from '@playwright/test'

test.describe('workspace', () => {
  
  const workspaceName = 'e2e test'


  test('Create new workspace and delete it', async ({ page }) => {
    await page.goto('/dashboard')
    await page.getByRole('button', { name: /Workspace/i }).nth(0).click()
    await page.getByRole('button', { name: /Create new workspace/i }).nth(0).click()
    await page.getByPlaceholder('e.g., Brand Monitoring Lab').fill(`${workspaceName}`)
    await page.getByPlaceholder('e.g., Monitor brand mentions across YouTube').fill('Track mentions of BrandIntel on YouTube')
    await page.getByRole('button', { name: 'Create workspace' }).click()
    await page.waitForTimeout(5000)
    await page.getByRole('link', { name: 'Settings' }).first().click()
    await page.waitForTimeout(5000)
    await page.getByRole('button', { name: 'Delete Workspace' }).click()
    await page.getByPlaceholder(`${workspaceName}`).fill(workspaceName)
    await page.getByRole('button', { name: 'Delete Workspace' }).nth(1).click()
  })

  test('Add a source and delete it', async ({ page }) => {
    const sourceUrl = 'https://www.youtube.com/@NDL'

    await page.goto('/dashboard')
    await page.getByRole('link', { name: 'Sources' }).first().click()
    await page.waitForTimeout(5000)
    await page.getByRole('button', { name: 'Add source' }).first().click()

    await page.getByPlaceholder('https://www.youtube.com/@OpenAI').fill(sourceUrl)
    await page.getByRole('button', { name: 'Add source' }).nth(1).click()
    await page.waitForTimeout(5000)
    await page.getByRole('button', { name: 'Remove' }).nth(0).click()
  })

  test('Add an aspect and delete it', async ({ page }) => {
    const aspectName = 'Pricing'
    const aspectDescription = 'How users feel about pricing and value'

    await page.goto('/dashboard')
    await page.getByRole('link', { name: 'Settings' }).first().click()
    await page.waitForTimeout(5000)
    await page.getByPlaceholder('Aspect name, e.g. pricing').fill(aspectName)
    await page.getByPlaceholder('Optional description').fill(aspectDescription)
    await page.getByRole('button', { name: 'Add aspect' }).first().click()
    await page.getByRole('button', { name: 'Delete' }).first().click()
  })
  
})




