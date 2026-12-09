import { expect, type Page } from '@playwright/test'

export async function openExperimentCatalog(page: Page) {
  // The client allows 30s for the report. Leave time for navigation before it starts.
  const pending = page.waitForResponse((response) =>
    response.request().method() === 'GET' &&
    new URL(response.url()).pathname === '/api/v1/experiments',
  { timeout: 35_000 })

  const [, response] = await Promise.all([page.goto('/experiments'), pending])
  expect(response.status(), 'Experiment catalog API status').toBe(200)
  expect(await response.finished(), 'Experiment catalog response body completed').toBeNull()
  await expect(page.getByRole('heading', { name: 'A/B Testing' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Experiment catalog', exact: true })).toBeVisible()
}
