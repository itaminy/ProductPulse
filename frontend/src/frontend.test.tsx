import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react'
import { Activity } from 'lucide-react'
import type { ReactNode } from 'react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, apiGet, downloadReport } from './api/client'
import { App } from './app/App'
import { MetricCard } from './components/ui/Cards'
import { DataTable } from './components/ui/DataTable'
import { EmptyState, ErrorState, LoadingSkeleton } from './components/ui/States'
import { FilterBar } from './features/filters/FilterBar'
import { common, pick, readFilters, type Options } from './features/filters/model'
import { useReport } from './hooks/useReport'
import { RfmHeatmap } from './pages/FinanceDashboards'
import { CohortMatrix } from './pages/ProductDashboards'
import { decimal, money, percent } from './utils/format'

const options: Options = {
  countries: ['US', 'GB'], acquisition_channels: [{ code: 'referral', name: 'Referral' }], currencies: ['USD'],
  grains: ['day', 'week', 'month'], observed_from: '2024-01-01', observed_through: '2025-12-31',
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  localStorage.clear()
  window.history.replaceState({}, '', '/')
})

describe('formatting and report states', () => {
  it('retains exact cents and selects compact type for large cash cards', () => {
    render(<MetricCard label="Net Cash" kind="money" value="2239248.90" description="Cash" icon={Activity}/>)
    expect(screen.getByText('$2,239,248.90')).toHaveAttribute('data-compact', 'true')
  })
  it('shows RFM counts for occupied cells and zero for empty score intersections', () => {
    render(<RfmHeatmap data={[{
      grain: 'heatmap', segment: null, r_score: 3, f_score: 2, m_score: null,
      users: 12, monetary: '210.01', cash_share: '1', average_frequency: '2.5', average_monetary: '17.5008',
    }]}/>)
    expect(screen.getByTitle('R3 × F2: 12 users')).toHaveTextContent('12')
    expect(screen.getByTitle('R1 × F1: 0 users')).toHaveTextContent('0')
  })
  it('renders refund counts, exact cash and null ratios in their respective units', () => {
    render(<DataTable rows={[{ full_refunds: 7, refunds: '5.335050', grr: null, nrr: '0.80439267', cac: '0E-20' }]}/>)
    expect(screen.getByRole('cell', { name: '7' })).toBeVisible()
    expect(screen.getByRole('cell', { name: '$5.33505' })).toBeVisible()
    expect(screen.getByRole('cell', { name: '80.44%' })).toBeVisible()
    expect(screen.getByRole('cell', { name: '$0.00' })).toBeVisible()
    expect(screen.getByLabelText('Not available')).toBeVisible()
  })
  it('distinguishes observed zero, censoring and missing cells', () => {
    const row = { cohort: '2025-12-01', segment: 'all', cohort_size: 10, cohort_complete: true, period_unit: 'month' }
    render(<CohortMatrix matrix="month" count={false} cells={[
      { ...row, period: 0, mature: true, returned_users: 0, retention: '0' },
      { ...row, period: 1, mature: false, returned_users: null, retention: null },
    ]}/>)
    expect(screen.getByRole('cell', { name: /M0: 0 returned of 10/ })).toHaveTextContent('0%')
    expect(screen.getByRole('cell', { name: /M1: Incomplete/ })).toHaveTextContent('—')
    expect(screen.getByRole('cell', { name: /M2: No observation/ })).toHaveTextContent('·')
  })
  it('sorts exact numbers in both directions and puts missing values last', () => {
    render(<DataTable rows={[{ group: 'larger', value: '9007199254740993.2' }, { group: 'missing', value: null },
      { group: 'smaller', value: '9007199254740993.1' }]} sortable/>)
    const column = screen.getByRole('button', { name: 'Value' })
    fireEvent.click(column)
    expect(screen.getAllByRole('row')[1]).toHaveTextContent('smaller')
    fireEvent.click(column)
    expect(screen.getAllByRole('row')[1]).toHaveTextContent('larger')
    expect(screen.getAllByRole('row').at(-1)).toHaveTextContent('missing')
  })
  it('preserves large decimal strings and formats USD and ratios', () => {
    expect(money('9007199254740993.123456', 'USD', true)).toBe('$9,007,199,254,740,993.123456')
    expect(money('226233.950000', 'USD')).toBe('$226,233.95')
    expect(decimal('99.995', 2, 2)).toBe('100.00')
    expect(percent('0.1253602305')).toBe('12.54%')
  })
  it('renders unavailable KPI without inventing dynamics', () => {
    render(<MetricCard label="DAU" value={null} change={null} description="Unique active users" icon={Activity}/>)
    expect(screen.getByRole('article', { name: 'DAU' })).toHaveTextContent('—')
    expect(screen.queryByText('vs previous')).not.toBeInTheDocument()
  })
  it('provides explicit loading, empty, timeout and retry states', () => {
    const retry = vi.fn()
    render(<><LoadingSkeleton/><EmptyState/><ErrorState error={new ApiError('Too slow', 'timeout')} retry={retry}/></>)
    expect(screen.getByRole('status', { name: 'Loading report' })).toBeVisible()
    expect(screen.getByText('No records match these filters.')).toBeVisible()
    expect(screen.getByRole('alert')).toHaveTextContent('Request timed out')
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    expect(retry).toHaveBeenCalledOnce()
  })
})

describe('filtering and navigation', () => {
  it('sends sample-size parameters only after applying the form', async () => {
    window.history.replaceState({}, '', '/experiments/sample-size')
    const fetcher = vi.fn(async (url: string) => Response.json(url.includes('/sample-size?')
      ? { treatment: .12, control: 3835, treated: 3835, total: 7670, recruitment_days: null }
      : options))
    vi.stubGlobal('fetch', fetcher)
    render(<App/>)
    expect(fetcher.mock.calls.some(([url]) => url.includes('/sample-size?'))).toBe(false)
    fireEvent.click(await screen.findByRole('button', { name: 'Calculate sample size' }))
    expect(await screen.findByRole('article', { name: 'Total Sample Size' })).toHaveTextContent('7,670')
    expect(fetcher.mock.calls.some(([url]) => url.endsWith('/api/v1/filters'))).toBe(false)
    const request = fetcher.mock.calls.find(([url]) => url.includes('/sample-size?'))?.[0]
    expect(request).toContain('baseline=0.10')
    expect(request).not.toContain('calculate=')
  })
  it('initializes from source coverage and picks only endpoint-supported parameters', () => {
    const filters = readFilters(new URLSearchParams('country=US&grain=day'), options)
    expect(pick(filters, common)).toEqual({ start_date: '2024-01-01', end_date: '2025-12-31', country: 'US' })
  })
  it('applies filters explicitly, and clears the URL on reset', () => {
    function Harness() {
      const { search } = useLocation()
      return <><FilterBar values={readFilters(new URLSearchParams(search), options)} fields={common} options={options}/>
        <output data-testid="query">{search}</output></>
    }
    render(<MemoryRouter><Harness/></MemoryRouter>)
    fireEvent.change(screen.getByLabelText('Country'), { target: { value: 'US' } })
    expect(screen.getByTestId('query')).toBeEmptyDOMElement()
    fireEvent.click(screen.getByRole('button', { name: 'Apply filters' }))
    expect(screen.getByTestId('query')).toHaveTextContent('country=US')
    expect(screen.getByLabelText('Country')).toHaveValue('US')
    fireEvent.click(screen.getByRole('button', { name: 'Reset filters' }))
    expect(screen.getByTestId('query')).toBeEmptyDOMElement()
  })
  it('navigates from the experiment catalog and persists theme', async () => {
    window.history.replaceState({}, '', '/experiments')
    vi.stubGlobal('fetch', vi.fn(async (url: string) => Response.json(url.endsWith('/experiments') ? [] : options)))
    render(<App/>)
    expect(await screen.findByRole('heading', { name: 'A/B Testing' })).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: 'Switch to dark theme' }))
    expect(localStorage.getItem('productpulse-theme')).toBe('dark')
    fireEvent.click(screen.getByRole('link', { name: 'User Activity' }))
    expect(await screen.findByRole('heading', { name: 'User Activity' })).toBeVisible()
  })
})

describe('API transport', () => {
  it('maps unavailable and timed-out APIs to distinct errors', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValueOnce(new TypeError('offline'))
      .mockResolvedValueOnce(Response.json({ message: 'Database timeout' }, { status: 504 })))
    await expect(apiGet('/api/v1/filters')).rejects.toMatchObject({ kind: 'offline' })
    await expect(apiGet('/api/v1/filters')).rejects.toMatchObject({ kind: 'timeout' })
  })
  it('cancels superseded queries and does not keep stale reports as current', async () => {
    const signals: AbortSignal[] = []
    vi.stubGlobal('fetch', vi.fn((_url: string, options: RequestInit) => {
      signals.push(options.signal!)
      return new Promise((_, reject) => options.signal!.addEventListener('abort', () => reject(options.signal!.reason), { once: true }))
    }))
    const queryClient = new QueryClient()
    const wrapper = ({ children }: { children: ReactNode }) => <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    const { rerender, result } = renderHook(({ country }) => useReport('/api/v1/activity', { country }),
      { wrapper, initialProps: { country: 'US' } })
    await waitFor(() => expect(signals).toHaveLength(1))
    rerender({ country: 'GB' })
    await waitFor(() => expect(signals).toHaveLength(2))
    expect(signals[0].aborted).toBe(true)
    expect(result.current.data).toBeUndefined()
  })
  it('downloads only the expected safe attachment name', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(new Response('cash\n226233.95', {
      headers: { 'Content-Disposition': 'attachment; filename="productpulse-revenue.csv"' },
    })).mockResolvedValueOnce(new Response('invalid')))
    const create = vi.fn(() => 'blob:test')
    vi.stubGlobal('URL', Object.assign(class extends URL {}, { createObjectURL: create, revokeObjectURL: vi.fn() }))
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    await downloadReport('revenue', 'csv', { currency: 'USD' })
    expect(create).toHaveBeenCalledOnce()
    expect((click.mock.contexts[0] as HTMLAnchorElement).download).toBe('productpulse-revenue.csv')
    await expect(downloadReport('revenue', 'csv', {})).rejects.toMatchObject({ kind: 'server' })
  })
})
