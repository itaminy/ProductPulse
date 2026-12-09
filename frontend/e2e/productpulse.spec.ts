import { expect, test, type Page } from '@playwright/test'
import { mkdir, readFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { openExperimentCatalog } from './experiment-catalog'

const directory = new URL(process.env.PRODUCTPULSE_E2E_SCREENSHOTS
  ? '../test-results/screenshots/' : '../../docs/screenshots/', import.meta.url)
const image = (file: string) => fileURLToPath(new URL(file, directory))

async function overview(page: Page) {
  await page.goto('/')
  await waitForOverview(page)
}

async function waitForOverview(page: Page) {
  await expect(page.getByRole('heading', { name: 'Overview', exact: true })).toBeVisible()
  const card = (label: string) => page.getByRole('article', { name: label, exact: true })
  await expect(card('Total Users')).toContainText('10,000', { timeout: 55_000 })
  await expect(card('Daily Active Users')).toContainText('174')
  await expect(card('Weekly Active Users')).toContainText('721')
  await expect(card('Monthly Active Users')).toContainText('1,388')
  await expect(card('MRR')).toContainText('$16,317.00')
  await expect(card('ARR')).toContainText('$195,804.00')
  await expect(card('Net Cash')).toContainText('$226,233.95')
  await expect(page.getByRole('img', { name: 'Active users over time' }).locator('.scatterlayer')).toBeAttached({ timeout: 55_000 })
  await expect(page.getByRole('img', { name: 'Behavioral user segments' }).locator('.pielayer')).toBeAttached({ timeout: 55_000 })
  await expect(page.getByRole('img', { name: 'Monthly recurring revenue' }).locator('.scatterlayer')).toBeAttached({ timeout: 55_000 })
  await expect(page.getByRole('img', { name: 'New registrations over time' }).locator('.scatterlayer')).toBeAttached({ timeout: 55_000 })
  await expect(page.getByRole('img', { name: 'User counts by onboarding stage' }).locator('.barlayer')).toBeAttached({ timeout: 55_000 })
  await page.evaluate(() => document.fonts.ready)
}

async function noOverflow(page: Page) {
  const metrics = await page.evaluate(() => ({
    document: document.documentElement.scrollWidth,
    viewport: document.documentElement.clientWidth,
    cards: Array.from(document.querySelectorAll('.metric-card'), (card) => ({
      width: card.clientWidth, scroll: card.scrollWidth,
    })),
  }))
  expect(metrics.document).toBeLessThanOrEqual(metrics.viewport)
  expect(metrics.cards.every(({ width, scroll }) => scroll <= width + 1)).toBe(true)
}

test('Medium: exact KPI, plots, themes, monitoring and report download over live API', async ({ page }) => {
  await mkdir(directory, { recursive: true })
  await overview(page)
  await noOverflow(page)
  await page.screenshot({ path: image('overview-light.png'), fullPage: true, animations: 'disabled' })
  await page.getByRole('button', { name: 'Switch to dark theme' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await page.reload()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await waitForOverview(page)
  await page.screenshot({ path: image('overview-dark.png'), fullPage: true, animations: 'disabled' })
  await page.getByRole('button', { name: 'Switch to light theme' }).click()
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Export', exact: true }).click()
  const csv = await download
  expect(csv.suggestedFilename()).toBe('productpulse-overview.csv')
  expect(await readFile(await csv.path(), 'utf8')).toContain('226233.950000')
  await page.getByLabel('Export format').selectOption('json')
  const jsonDownload = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Export', exact: true }).click()
  const json = await jsonDownload
  expect(json.suggestedFilename()).toBe('productpulse-overview.json')
  const exported = JSON.parse(await readFile(await json.path(), 'utf8'))
  expect(exported.data.current.metrics.net_cash).toBe('226233.950000')
  await page.getByRole('link', { name: 'Data Quality', exact: true }).click()
  await expect(page.getByRole('article', { name: 'Processed Records' })).toContainText('721,968')
  await expect(page.getByText('No quarantined records in this run.')).toBeVisible()
  await page.screenshot({ path: image('data-quality.png'), fullPage: true, animations: 'disabled' })
  await page.getByRole('link', { name: 'ETL History', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Import runs' })).toBeVisible()
  await expect(page.getByRole('cell', { name: 'Succeeded' })).toBeVisible()
  await page.screenshot({ path: image('etl-history.png'), fullPage: true, animations: 'disabled' })
  await page.getByLabel('Run status').selectOption('failed')
  await expect(page.getByText('No records match these filters.')).toBeVisible()
})

for (const [width, height] of [[1920, 1080], [1440, 900], [1366, 768], [1024, 768], [390, 844]]) {
  test(`responsive coverage at ${width}×${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height })
    await overview(page)
    await noOverflow(page)
    if (width === 1366) await page.screenshot({ path: image('overview-1366.png'), animations: 'disabled' })
    if (width === 390) {
      await page.screenshot({ path: image('overview-mobile.png'), fullPage: true, animations: 'disabled' })
      await page.getByRole('button', { name: 'Open navigation' }).click()
      await page.getByRole('link', { name: 'User Activity', exact: true }).click()
      await expect(page.getByRole('heading', { name: 'User Activity', exact: true })).toBeVisible()
      await expect(page.getByRole('region', { name: 'User Activity', exact: true })).toBeVisible({ timeout: 55_000 })
      await noOverflow(page)
    }
  })
}

test('applied filters persist in the URL and drive subsequent routes', async ({ page }) => {
  await page.goto('/activity')
  await expect(page.getByLabel('Country')).toBeVisible()
  await page.getByLabel('Country').selectOption('US')
  expect(new URL(page.url()).searchParams.has('country')).toBe(false)
  const request = page.waitForResponse((response) => response.url().includes('/api/v1/activity') && response.url().includes('country=US'))
  await page.getByRole('button', { name: 'Apply filters' }).click()
  expect((await request).status()).toBe(200)
  await expect(page).toHaveURL(/country=US/)
  await page.getByRole('link', { name: 'Conversion Funnels' }).click()
  await expect(page.getByLabel('Country')).toHaveValue('US')
  await page.getByRole('button', { name: 'Reset filters' }).click()
  expect(new URL(page.url()).search).toBe('')
})

test('remaining analytics routes and the experiment catalog display live data', async ({ page }) => {
  for (const [path, title] of [
    ['/funnels', 'Conversion Funnels'], ['/cohorts', 'Cohort Analysis'], ['/retention', 'Retention'],
    ['/churn', 'Churn'], ['/segments', 'User Segments'], ['/revenue', 'Revenue'], ['/mrr', 'Recurring Revenue'],
    ['/acquisition', 'Acquisition'], ['/rfm', 'RFM Analysis'],
  ]) {
    await page.goto(path)
    await expect(page.getByRole('heading', { name: title, exact: true })).toBeVisible()
    await expect(page.getByRole('region', { name: title, exact: true })).toBeVisible({ timeout: 55_000 })
    await noOverflow(page)
  }
  await openExperimentCatalog(page)
})
