import { expect, test } from '@playwright/test'
import { mkdir, readFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'

const directory = new URL(process.env.PRODUCTPULSE_E2E_SCREENSHOTS
  ? '../test-results/screenshots/' : '../../docs/screenshots/', import.meta.url)
const routes = [
  ['activity', 'User Activity', 'Active users over time'],
  ['funnels', 'Conversion Funnels', 'Users by funnel stage'],
  ['cohorts', 'Cohort Analysis', ''],
  ['retention', 'Retention', 'Return rate by horizon'],
  ['churn', 'Churn', 'Churn rates by period'],
  ['segments', 'User Segments', 'Behavior segment share'],
  ['acquisition', 'Acquisition', 'Registrations by channel'],
] as const

for (const [route, name, chart] of routes) {
  test(`${name} renders live data and adapts in both themes`, async ({ page }) => {
    await mkdir(directory, { recursive: true })
    const started = Date.now()
    await page.goto('/' + route)
    await expect(page.getByRole('region', { name, exact: true })).toBeVisible({ timeout: 40_000 })
    if (chart) await expect(page.getByRole('region', { name: chart, exact: true }).locator('.main-svg').first()).toBeVisible()
    console.log(`Dashboard ready ${route}: ${Date.now() - started} ms`)
    await page.evaluate(() => document.fonts.ready)
    for (const theme of ['light', 'dark']) {
      await page.setViewportSize({ width: 1440, height: 900 })
      if (theme === 'dark') await page.getByRole('button', { name: 'Switch to dark theme' }).click()
      for (const [width, height] of [[1440, 900], [1920, 1080], [1366, 768], [1024, 768], [390, 844]]) {
        await page.setViewportSize({ width, height })
        await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
        if (width === 1440 || (width === 390 && route === 'cohorts')) {
          await page.screenshot({ path: fileURLToPath(new URL(`dashboard-${route}-${theme}${width === 390 ? '-mobile' : ''}.png`, directory)),
            animations: 'disabled' })
        }
      }
    }
    await page.setViewportSize({ width: 1440, height: 900 })
    if (route === 'segments') {
      await page.getByRole('combobox', { name: 'Behavior segment' }).selectOption('Power Users')
      await page.getByRole('button', { name: 'Apply filters' }).click()
      const members = page.getByRole('region', { name, exact: true })
      await expect(members.getByRole('row').nth(1)).toContainText('Power Users')
      await expect(page).toHaveURL(/behavior=Power\+Users/)
    }
    if (route === 'churn') {
      await page.getByRole('combobox', { name: 'Trend period' }).selectOption('week')
      const weekly = page.waitForResponse((response) => response.url().includes('/churn/trend?') && response.url().includes('grain=week'))
      await page.getByRole('button', { name: 'Apply filters' }).click()
      expect((await weekly).status()).toBe(200)
    }
    if (route === 'acquisition') {
      await page.getByRole('spinbutton', { name: 'Payment window (days)' }).fill('30')
      await page.getByRole('button', { name: 'Apply filters' }).click()
      await expect(page.getByRole('region', { name: 'Activation and first payment' }).locator('.barlayer')).toBeAttached()
      await expect(page).toHaveURL(/horizon=30/)
    }
  })
}

test('Medium control values, views, chart controls, and scoped export', async ({ page }) => {
  const scope = 'start_date=2024-01-01&end_date=2025-11-30&as_of_date=2026-01-01'
  await page.goto('/activity')
  for (const [label, value] of [['DAU', '174'], ['WAU', '721'], ['MAU', '1,388'], ['DAU / MAU', '12.54%']]) {
    await expect(page.getByRole('article', { name: label, exact: true })).toContainText(value)
  }
  const active = page.getByRole('region', { name: 'Active users over time' })
  await expect(active.locator('.legendtext')).toHaveCount(3)
  await active.locator('.legendtoggle').first().click()
  await expect(active.locator('.traces').first()).toHaveCSS('opacity', '0.5')
  await active.locator('[data-title="Zoom"]').click()
  await active.locator('[data-title="Reset axes"]').click()
  const png = page.waitForEvent('download')
  await active.locator('[data-title="Download plot as a png" i]').click()
  expect((await png).suggestedFilename()).toMatch(/\.png$/)

  await page.goto('/funnels?' + scope)
  await page.getByRole('combobox', { name: 'Funnel', exact: true }).selectOption('activation', { timeout: 10_000 })
  await page.getByRole('button', { name: 'Apply filters' }).click()
  const funnels = page.getByRole('region', { name: 'Conversion Funnels', exact: true })
  await expect(funnels.getByRole('row').filter({ hasText: 'project_created' })).toContainText('6,435')
  await expect(funnels.getByRole('row').filter({ hasText: 'successful_payment' })).toContainText('908')
  await page.getByLabel('Counting mode').selectOption('independent')
  await page.getByRole('button', { name: 'Apply filters' }).click()
  await expect(page).toHaveURL(/mode=independent/)

  await page.goto('/cohorts?' + scope)
  const matrix = page.getByRole('region', { name: 'Cohort Analysis' })
  const jan = matrix.getByRole('row').filter({ hasText: '2024-01-01' })
  await expect(jan.getByRole('cell', { name: /M1: .*60\.37%/ })).toBeVisible()
  await expect(jan.getByRole('cell', { name: /M6: .*4\.61%/ })).toBeVisible()
  await page.getByLabel('Cohort period').selectOption('week')
  await page.getByLabel('Show').selectOption('counts')
  await page.getByRole('button', { name: 'Apply filters' }).click()
  await expect(matrix.getByRole('columnheader', { name: 'W12' })).toBeVisible()
  await page.getByRole('button', { name: 'Next' }).click()
  await expect(page).toHaveURL(/offset=156/)
  const csv = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Export page' }).click()
  expect((await csv).suggestedFilename()).toBe('productpulse-retention.csv')
  expect((await readFile(await (await csv).path(), 'utf8')).trim().split(/\r?\n/)).toHaveLength(157)

  await page.goto('/retention?' + scope.replace('2025-11-30', '2025-09-30') + '&split=onboarding&horizon_view=30')
  const horizons = page.getByRole('region', { name: 'Retention horizons' })
  await expect(horizons.getByRole('cell', { name: '12.54%' })).toBeVisible()
  await expect(horizons.getByRole('cell', { name: '1.37%' })).toBeVisible()
})

test('obsolete request is aborted and activity recovers from API errors and empty data', async ({ page }) => {
  await page.goto('/activity')
  await expect(page.getByRole('region', { name: 'User Activity', exact: true })).toBeVisible()
  const activity = '**/api/v1/activity?*'
  let deferred: (() => void) | undefined
  const hold = new Promise<void>((resolve) => { deferred = resolve })
  await page.route(activity, async (route) => {
    const country = new URL(route.request().url()).searchParams.get('country')
    if (country === 'US') { await hold; await route.continue().catch(() => undefined); return }
    await route.fulfill({ status: 503, json: { message: 'Unavailable for test' } })
  })
  const cancelled = page.waitForEvent('requestfailed', (request) => request.url().includes('/api/v1/activity?') && request.url().includes('country=US'))
  const started = page.waitForRequest((request) => request.url().includes('/api/v1/activity?') && request.url().includes('country=US'))
  await page.getByLabel('Country').selectOption('US')
  await page.getByRole('button', { name: 'Apply filters' }).click()
  await started
  await page.getByLabel('Country').selectOption('')
  await page.getByLabel('Start date').fill('2023-12-01')
  await page.getByRole('button', { name: 'Apply filters' }).click()
  await cancelled
  deferred?.()
  await expect(page.getByRole('alert')).toContainText('Unavailable for test')
  await page.unroute(activity)
  await page.route(activity, (route) => route.fulfill({ json: { data: [], warnings: [] } }))
  await page.getByRole('button', { name: 'Retry' }).click()
  await expect(page.getByText('No records match these filters.')).toBeVisible()
})
