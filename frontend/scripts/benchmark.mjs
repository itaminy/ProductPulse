/* global URL: readonly, performance: readonly, document: readonly, requestAnimationFrame: readonly */
import { chromium } from 'playwright'
import { mkdir, writeFile } from 'node:fs/promises'
import { dirname, join } from 'node:path'
import { parseArgs } from 'node:util'

const { values: options } = parseArgs({ options: {
  base: { type: 'string', default: 'http://127.0.0.1:4173' },
  compare: { type: 'string' },
  output: { type: 'string' }, screenshots: { type: 'string' },
  visual: { type: 'boolean', default: false }, repeats: { type: 'string', default: '3' },
  only: { type: 'string' },
} })
const base = new URL(options.base)
const bases = [base, ...(options.compare ? [new URL(options.compare)] : [])]
const repeats = Number(options.repeats)
if (bases.some((url) => url.protocol !== 'http:' || url.hostname !== '127.0.0.1' || url.username || !url.port) ||
    !options.output || !Number.isSafeInteger(repeats) || repeats < 1) {
  throw new Error('Supply a loopback HTTP address, an output file and a positive repetition count.')
}

const routes = [
  ['/', 'Overview', 'img', 'Active users over time'],
  ['/activity', 'User Activity', 'region', 'Active users over time'],
  ['/funnels', 'Conversion Funnels', 'region', 'Conversion Funnels'],
  ['/cohorts', 'Cohort Analysis', 'region', 'Cohort Analysis'],
  ['/retention', 'Retention', 'region', 'Retention horizons'],
  ['/churn', 'Churn', 'region', 'Churn'],
  ['/segments', 'User Segments', 'region', 'User Segments'],
  ['/revenue', 'Revenue', 'region', 'Revenue'],
  ['/mrr', 'Recurring Revenue', 'region', 'MRR waterfall'],
  ['/acquisition', 'Acquisition', 'region', 'Channel unit economics'],
  ['/rfm', 'RFM Analysis', 'region', 'RFM Analysis'],
  ['/experiments', 'A/B Testing', 'region', 'Experiment catalog'],
  ['/experiments/onboarding_redesign', 'Onboarding Redesign', 'region', 'Variant allocation'],
  ['/experiments/sample-size?calculate=1', 'Sample Size Calculator', 'article', 'Total Sample Size'],
  ['/data-quality', 'Data Quality', 'article', 'Processed Records'],
  ['/etl-history', 'ETL History', 'heading', 'Import runs'],
]
const sizes = [[1920, 1080], [1440, 900], [1366, 768], [1024, 768], [390, 844]]
const selectedRoutes = options.only ? routes.filter(([path]) => options.only.split(',').includes(path)) : routes
if (!selectedRoutes.length) throw new Error('No benchmark routes matched.')

async function ready(page, route) {
  await page.getByRole('heading', { name: route[1], exact: true }).waitFor({ timeout: 75000 })
  if (route[0] === '/' || route[0] === '/revenue') {
    const metric = route[0] === '/' ? 'Net Cash' : 'Gross Cash'
    await page.getByRole('article', { name: metric, exact: true }).waitFor({ timeout: 75000 })
  }
  const target = page.getByRole(route[2], { name: route[3], exact: true })
  await target.waitFor({ timeout: 75000 })
  if (route[3] === 'Active users over time' || route[3] === 'MRR waterfall') {
    await target.locator('.main-svg').first().waitFor({ timeout: 75000 })
  }
}

const browser = await chromium.launch({ channel: 'msedge' })
const results = { browser: browser.version(), base: base.origin, mode: options.visual ? 'visual' : 'timing', runs: [] }
try {
  if (options.screenshots) await mkdir(options.screenshots, { recursive: true })
  if (!options.visual) {
    for (const route of options.only ? selectedRoutes : routes.filter(([path]) => ['/activity', '/experiments'].includes(path))) {
      for (let i = 0; i < repeats; i++) {
        for (const variant of (i % 2 ? [...bases].reverse() : bases)) {
          const context = await browser.newContext({ baseURL: variant.origin, viewport: { width: 1440, height: 900 } })
          try {
            const page = await context.newPage()
            const entry = { route: route[0], server: variant.origin, firstNavigation: i === 0, coldBrowserContext: true }
            const start = Date.now()
            await page.goto(route[0])
            if (route[0] === '/activity') {
              await page.getByRole('article', { name: 'DAU', exact: true }).waitFor({ timeout: 75000 })
              entry.kpi_ms = Date.now() - start
            }
            await ready(page, route)
            entry.ready_ms = Date.now() - start
            entry.resources = await page.evaluate(() => performance.getEntriesByType('resource').map((resource) => ({
              path: new URL(resource.name).pathname, duration_ms: resource.duration, transfer_bytes: resource.transferSize,
              start_ms: resource.startTime, response_end_ms: resource.responseEnd, kind: resource.initiatorType,
            })))
            results.runs.push(entry)
          } finally {
            await context.close()
          }
        }
      }
    }
  } else {
    const context = await browser.newContext({ baseURL: base.origin, viewport: { width: 1440, height: 900 } })
    const page = await context.newPage()
    for (const route of selectedRoutes) {
      const result = { route: route[0], viewports: [], responseErrors: [] }
      const listener = (response) => {
        if (response.url().startsWith(base.origin + '/api/') && response.status() >= 400) {
          result.responseErrors.push({ route: new URL(response.url()).pathname, status: response.status() })
        }
      }
      page.on('response', listener)
      try {
        await page.setViewportSize({ width: 1440, height: 900 })
        await page.goto(route[0])
        await ready(page, route)
        await page.waitForLoadState('networkidle', { timeout: 45000 })
        await page.evaluate(() => document.fonts.ready)
        for (const theme of ['light', 'dark']) {
          await page.setViewportSize({ width: 1440, height: 900 })
          const isDark = await page.locator('html').getAttribute('data-theme') === 'dark'
          if ((theme === 'dark') !== isDark) {
            await page.getByRole('button', { name: `Switch to ${theme} theme` }).click()
          }
          for (const [width, height] of sizes) {
            await page.setViewportSize({ width, height })
            await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))))
            const layout = await page.evaluate(() => ({
              overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth,
              wrappedCurrency: Array.from(document.querySelectorAll('.metric-number[data-compact="true"]')).filter((element) => {
                const text = document.createRange()
                text.selectNodeContents(element)
                return text.getClientRects().length > 1
              }).length,
            }))
            result.viewports.push({ width, height, theme, ...layout })
            if (options.screenshots && (width === 1440 || (width === 390 && theme === 'light'))) {
              const slug = route[0].replace(/^\//, '').replace(/[^a-z0-9/]/gi, '-').replaceAll('/', '-') || 'overview'
              await page.screenshot({ path: join(options.screenshots, `${slug}-${theme}-${width}.png`), animations: 'disabled' })
            }
          }
        }
      } catch (error) {
        result.error = String(error).split('\n')[0]
      } finally {
        page.off('response', listener)
        results.runs.push(result)
        await mkdir(dirname(options.output), { recursive: true })
        await writeFile(options.output, JSON.stringify(results, null, 2) + '\n')
      }
    }
    await context.close()
  }
} finally {
  await browser.close()
  await mkdir(dirname(options.output), { recursive: true })
  await writeFile(options.output, JSON.stringify(results, null, 2) + '\n')
}
