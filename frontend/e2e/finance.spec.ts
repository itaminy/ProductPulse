import { expect, test } from '@playwright/test'
import { mkdir, readFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'

const folder = new URL(process.env.PRODUCTPULSE_E2E_SCREENSHOTS
  ? '../test-results/screenshots/' : '../../docs/screenshots/', import.meta.url)
const sizes = [[1920, 1080], [1440, 900], [1366, 768], [1024, 768], [390, 844]]
const screens = [
  ['revenue', 'Revenue', 'Monthly cash flows'],
  ['mrr', 'Recurring Revenue', 'MRR waterfall'],
  ['acquisition', 'Channel unit economics', 'Spend and cohort cash'],
  ['rfm', 'RFM Analysis', 'RFM score distribution'],
] as const

for (const [route, table, chart] of screens) {
  test(`${route} renders real data at five widths in both themes`, async ({ page }) => {
    await mkdir(folder, { recursive: true })
    const before = Date.now()
    await page.goto(route === 'mrr' ? '/mrr?movement_month=2025-11-01' : '/' + route)
    await expect(page.getByRole('region', { name: table, exact: true })).toBeVisible({ timeout: 40_000 })
    const chartArea = page.getByRole('region', { name: chart, exact: true })
    await expect(chartArea.locator('.main-svg').first()).toBeVisible({ timeout: 25_000 })
    console.log(`Financial dashboard ready ${route}: ${Date.now() - before} ms`)
    await page.evaluate(() => document.fonts.ready)
    for (const theme of ['light', 'dark']) {
      await page.setViewportSize({ width: 1440, height: 900 })
      if (theme === 'dark') await page.getByRole('button', { name: 'Switch to dark theme' }).click()
      for (const [width, height] of sizes) {
        await page.setViewportSize({ width, height })
        await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
        if (width === 1440 || (width === 390 && theme === 'light')) {
          if (route === 'acquisition') await page.locator('#acquisition-finance').evaluate((element) => element.scrollIntoView())
          else if (route === 'mrr') await chartArea.evaluate((element) => element.closest('section')?.scrollIntoView())
          else await page.evaluate(() => window.scrollTo(0, 0))
          await page.screenshot({ animations: 'disabled', path: fileURLToPath(new URL(
            `finance-${route}-${theme}${width === 390 ? '-mobile' : ''}.png`, folder)) })
        }
      }
    }
  })
}

test('Revenue controls, MRR movement waterfall and exports', async ({ page }) => {
  await page.goto('/revenue')
  for (const [label, value] of [['MRR', '$16,317.00'], ['ARR', '$195,804.00'], ['Gross Cash', '$231,569.00'],
    ['Refunds', '$5,335.05'], ['Net Cash', '$226,233.95'], ['ARPU', '$23.61'], ['ARPPU', '$70.70']]) {
    await expect(page.getByRole('article', { name: label, exact: true })).toContainText(value, { timeout: 25_000 })
  }
  const plan = page.getByRole('combobox', { name: 'Plan', exact: true })
  await expect(plan.locator('option').nth(1)).toBeAttached()
  const planCode = await plan.locator('option').nth(1).getAttribute('value')
  await plan.selectOption(planCode!)
  await expect(page.getByRole('region', { name: 'Plan snapshot detail' }).getByRole('row').nth(1)).toContainText(planCode!)
  await expect(page.getByRole('region', { name: 'Paid plan transition matrix' })).toBeAttached()
  await page.getByRole('link', { name: 'MRR movement' }).click()
  await page.getByRole('combobox', { name: 'Movement month' }).selectOption('2025-11-01')
  await expect(page.getByRole('region', { name: 'Selected month movements' })).toContainText('-$3,624.00')
  await expect(page.getByText(/Largest monthly decline.*758/)).toBeVisible()
  const download = page.waitForEvent('download')
  await page.getByRole('region', { name: 'MRR waterfall' }).locator('[data-title="Download plot as a png" i]').click()
  expect((await download).suggestedFilename()).toBe('productpulse-mrr-waterfall.png')
  await page.getByLabel('Export format').selectOption('json')
  const json = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Export', exact: true }).click()
  const result = JSON.parse(await readFile(await (await json).path(), 'utf8'))
  expect(result.data).toHaveLength(24)
  expect(result.data.every((row: { reconciled: boolean }) => row.reconciled)).toBe(true)
})

test('Acquisition keeps product graphs and applies comparable maturity and country filters', async ({ page }) => {
  await page.goto('/acquisition?start_date=2024-01-01&end_date=2025-09-30&as_of_date=2026-01-01&horizon=90')
  await expect(page.getByRole('region', { name: 'Activation and first payment' }).locator('.barlayer')).toBeAttached()
  const table = page.getByRole('region', { name: 'Channel unit economics' })
  await expect(table.getByRole('row')).toHaveCount(9)
  await expect(table.getByRole('row').filter({ hasText: 'referral' })).toContainText('4.74×')
  await page.getByRole('combobox', { name: 'LTV cohort maturity' }).selectOption('true')
  await page.getByRole('button', { name: 'Apply filters' }).click()
  await expect(page).toHaveURL(/common_maturity=true/)
  await expect(page.getByRole('region', { name: 'Cumulative cohort LTV' }).locator('.scatterlayer')).toBeAttached()
  await page.getByRole('combobox', { name: 'Country' }).selectOption('US')
  await page.getByRole('button', { name: 'Apply filters' }).click()
  await expect(table.getByRole('row').filter({ hasText: 'referral' }).getByRole('cell').nth(5)
    .getByLabel('Not available')).toBeVisible()
})

test('RFM segment filter, heatmap, current page CSV and sorting', async ({ page }) => {
  await page.goto('/rfm?limit=5')
  await expect(page.getByRole('region', { name: 'Recency by frequency heatmap' })).toBeVisible()
  await page.getByRole('combobox', { name: 'RFM segment' }).selectOption('Champions')
  await page.getByRole('button', { name: 'Apply filters' }).click()
  const table = page.getByRole('region', { name: 'RFM Analysis', exact: true })
  await expect(table.getByRole('row')).toHaveCount(6)
  await expect(table.getByRole('row').nth(1)).toContainText('Champions')
  await table.getByRole('button', { name: 'Monetary', exact: true }).click()
  await expect(table.getByRole('columnheader', { name: 'Monetary' })).toHaveAttribute('aria-sort', 'ascending')
  const pending = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Export page' }).click()
  const csv = await readFile(await (await pending).path(), 'utf8')
  expect(csv.trim().split(/\r?\n/)).toHaveLength(6)
  expect(csv).toContain('Champions')
})
