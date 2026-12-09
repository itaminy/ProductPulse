import { expect, test } from '@playwright/test'

test('@small Compose-compatible API, dashboard, query string and CSV', async ({ page, request }, testInfo) => {
  const query = 'start_date=2025-12-01&end_date=2025-12-31'
  const response = await request.get('/api/v1/activity?' + query)
  expect(response.ok()).toBe(true)
  const csv = await request.get('/api/v1/export?report=activity&format=csv&' + query)
  expect(csv.ok()).toBe(true)
  expect(await csv.text()).toContain('dau')

  await page.goto('/activity?' + query)
  await expect(page.getByRole('heading', { name: 'User Activity', exact: true })).toBeVisible()
  await expect(page).toHaveURL(/start_date=2025-12-01&end_date=2025-12-31/)
  await expect(page.getByRole('article', { name: 'DAU', exact: true })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Active users over time' }).locator('.main-svg').first()).toBeVisible()
  await page.screenshot({ path: testInfo.outputPath('activity-small.png'), animations: 'disabled' })
})
