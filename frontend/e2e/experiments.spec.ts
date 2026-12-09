import { chromium, expect, test } from '@playwright/test'
import { mkdir, readFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { openExperimentCatalog } from './experiment-catalog'

const folder = new URL(process.env.PRODUCTPULSE_E2E_SCREENSHOTS
  ? '../test-results/screenshots/' : '../../docs/screenshots/', import.meta.url)
const sizes = [[1440, 900], [1920, 1080], [1366, 768], [1024, 768], [390, 844]]
const views = [
  ['overview', '/experiments', 'Experiment catalog'],
  ['details', '/experiments/onboarding_redesign?horizon=7', 'Variant allocation'],
  ['calculator', '/experiments/sample-size?calculate=1&ratio=2&daily=250', ''],
] as const

for (const [name, path, label] of views) {
  test(`experiment ${name} is usable at five widths in both themes`, async ({ page }) => {
    await mkdir(folder, { recursive: true })
    const start = Date.now()
    await page.goto(path)
    if (label) await expect(page.getByRole('region', { name: label, exact: true })).toBeVisible({ timeout: 30_000 })
    else await expect(page.getByRole('article', { name: 'Total Sample Size' })).toBeVisible()
    if (name === 'details') await expect(page.getByRole('region', { name: 'Binary effects and confidence intervals' })
      .locator('.main-svg').first()).toBeVisible()
    console.log(`Experiment page ready ${name}: ${Date.now() - start} ms`)
    await page.evaluate(() => document.fonts.ready)
    for (const theme of ['light', 'dark']) {
      await page.setViewportSize({ width: 1440, height: 900 })
      if (theme === 'dark') await page.getByRole('button', { name: 'Switch to dark theme' }).click()
      for (const [width, height] of sizes) {
        await page.setViewportSize({ width, height })
        await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
        if (width === 1440 || (width === 390 && theme === 'light')) {
          await page.evaluate(() => window.scrollTo(0, 0))
          const suffix = width === 390 ? '-mobile' : ''
          await page.screenshot({ animations: 'disabled', path: fileURLToPath(new URL(`ab-${name}-${theme}${suffix}.png`, folder)) })
          if (name === 'details') {
            await page.locator('#statistical-analysis').evaluate((node) => node.scrollIntoView())
            await page.screenshot({ animations: 'disabled', path: fileURLToPath(new URL(`ab-analysis-${theme}${suffix}.png`, folder)) })
          }
        }
      }
    }
  })
}

test('overview filters, signup denominators, chart download and result CSV', async ({ page, baseURL }) => {
  await openExperimentCatalog(page)
  await expect(page.getByRole('article', { name: 'Total Experiments' })).toContainText('11')
  await page.getByRole('combobox', { name: 'Primary metric' }).selectOption('Sign-up Conversion')
  await page.getByRole('button', { name: 'Apply filters' }).click()
  await expect(page).toHaveURL(/metric=Sign-up\+Conversion/)
  await expect(page.getByRole('article', { name: 'Total Experiments' })).toContainText('1')
  await page.getByRole('link', { name: 'Signup Simplification' }).click()
  await expect(page.getByText('signup attempt', { exact: true })).toBeVisible()
  await expect(page.getByText(/No guardrail is available/)).toBeVisible()
  const table = page.getByRole('region', { name: 'Statistical comparisons' })
  await expect(table.getByRole('row').nth(1)).toContainText('1,736')
  await expect(table.getByRole('row').nth(1)).toContainText('1,792')
  const csv = page.waitForEvent('download')
  await page.getByLabel('Export format').selectOption('csv')
  await page.getByRole('button', { name: 'Export', exact: true }).click()
  const file = await csv
  expect(file.suggestedFilename()).toBe('productpulse-experiment.csv')
  expect(await readFile(await file.path(), 'utf8')).toContain('control_n,treatment_n')
  const pngBrowser = await chromium.launch({ channel: process.env.CI ? undefined : 'msedge' })
  try {
    const chartPage = await pngBrowser.newPage({ baseURL })
    await chartPage.goto('/experiments/signup_simplification')
    const chart = chartPage.getByRole('region', { name: 'Binary effects and confidence intervals' })
    const png = chartPage.waitForEvent('download')
    await chart.locator('[data-title="Download plot as a png" i]').click()
    const image = await png
    expect(image.suggestedFilename()).toMatch(/\.png$/)
    expect((await readFile(await image.path())).subarray(0, 8).toString('hex')).toBe('89504e470d0a1a0a')
  } finally {
    await pngBrowser.close()
  }
})

test('calculator, validation and recoverable API error', async ({ page }) => {
  await page.goto('/experiments/sample-size')
  await page.getByRole('button', { name: 'Calculate sample size' }).click()
  await expect(page.getByRole('article', { name: 'Total Sample Size' })).toContainText('7,670')
  await page.getByRole('spinbutton', { name: 'Baseline conversion rate' }).fill('.99')
  await page.getByRole('button', { name: 'Calculate sample size' }).click()
  await expect(page.getByRole('alert')).toContainText('Report unavailable')
  await page.getByRole('spinbutton', { name: 'Baseline conversion rate' }).fill('.1')
  await page.getByRole('spinbutton', { name: 'Estimated eligible participants per day' }).fill('250')
  await page.getByRole('button', { name: 'Calculate sample size' }).click()
  await expect(page.getByRole('article', { name: 'Estimated Recruitment Duration (days)' })).toContainText('31')
})
