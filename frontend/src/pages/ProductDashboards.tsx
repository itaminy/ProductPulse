import { Activity } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'
import type { ReactNode } from 'react'
import type { Data } from 'plotly.js'
import type { ApiData, Params } from '../api/client'
import { Chart } from '../components/charts/Chart'
import { PageHeader } from '../components/layout/PageHeader'
import { ChartCard, MetricCard } from '../components/ui/Cards'
import { DataTable } from '../components/ui/DataTable'
import { ExportButton } from '../components/ui/ExportButton'
import { Pagination } from '../components/ui/Pagination'
import { EmptyState, QueryState } from '../components/ui/States'
import { FilterBar, type CustomField } from '../features/filters/FilterBar'
import { common, pick, readFilters, snapshot, type Options } from '../features/filters/model'
import { useReport } from '../hooks/useReport'
import { decimal, percent, title } from '../utils/format'
import { lazy, Suspense } from 'react'
import { LoadingSkeleton } from '../components/ui/States'

const AcquisitionFinance = lazy(() => import('./FinanceDashboards').then(({ AcquisitionFinance: View }) => ({ default: View })))

type Props = { options: Options }
const choice = (key: string, label: string, ...values: string[]): CustomField => ({
  key, label, options: values.map((value) => ({ value, label: title(value) })),
})
const splits = choice('split', 'Split by', 'none', 'channel', 'country', 'onboarding')
const fieldsOf = (fields: string) => fields.split(' ').map((key) => ({ key }))
const number = (value: unknown) => value == null ? null : Number(value)
type Row = Record<string, unknown>

function highest<T extends Row>(rows: T[], key: keyof T): T | undefined {
  return rows.reduce<T | undefined>((best, row) =>
    row[key] != null && (!best || Number(row[key]) > Number(best[key])) ? row : best, undefined)
}

function useFilters(options: Options, defaults: Record<string, string> = {}) {
  const [search] = useSearchParams()
  return { ...readFilters(new URLSearchParams(), options), ...defaults, ...Object.fromEntries(search) }
}

function shiftDate(date: string | null | undefined, days: number) {
  if (!date) return ''
  const value = new Date(date + 'T00:00:00Z')
  value.setUTCDate(value.getUTCDate() + days)
  return value.toISOString().slice(0, 10)
}

function Frame({ name, label, description, options, values, params, fields, custom, paged, children }: Props & {
  name: string; label: string; description: string; values: Record<string, string>; params: Params
  fields: readonly string[]; custom?: CustomField[]; paged?: boolean; children: ReactNode
}) {
  return <>
    <PageHeader title={label} description={description}>
      <ExportButton report={name} params={params} page={paged}/>
    </PageHeader>
    <FilterBar values={values} options={options} fields={[...fields, ...(custom ?? []).map(({ key }) => key)]} custom={custom}/>
    {children}
  </>
}

function Trend({ name, rows, x, series, rate = false, bar = false, highlight }: {
  name: string; rows: readonly Row[]; x: string; series: readonly string[]; rate?: boolean; bar?: boolean; highlight?: string
}) {
  const data = series.map((key): Data => ({
    name: title(key), x: rows.map((row) => String(row[x])), y: rows.map((row) => number(row[key])),
    hovertemplate: rate ? '%{y:.2%}<extra>%{fullData.name}</extra>' : undefined,
    ...(bar ? { type: 'bar', ...(highlight ? { marker: { color: rows.map((row) => row[x] === highlight ? '#78244C' : '#0677A1') } } : {}) }
      : { type: 'scatter', mode: rows.length > 90 ? 'lines' : 'lines+markers', connectgaps: false }),
  }))
  return <ChartCard title={name}>{data.some((trace) => 'y' in trace && Array.isArray(trace.y) && trace.y.some((value) => value !== null))
    ? <Chart label={name} data={data} interactive layout={{ yaxis: rate ? { tickformat: '.0%' } : {},
      xaxis: bar ? { tickangle: -25 } : {} }}/>
    : <EmptyState>No complete observations match these filters.</EmptyState>}</ChartCard>
}

function Metrics({ row, keys, rates = [] }: { row: Row; keys: [string, string, string][]; rates?: string[] }) {
  return <div className="dashboard-metrics">{keys.map(([key, label, description], index) => <MetricCard key={key}
    label={label} value={row[key] == null ? null : key.endsWith('_seconds') ? decimal(String(row[key]), 1, 1) + ' s' : String(row[key])} icon={Activity}
    kind={rates.includes(key) ? 'percent' : 'number'} accent={index % 2 ? 'wine' : 'blue'} description={description}/>)}</div>
}

function Detail<T extends object>({ label, data, keys, currency, pagination }: {
  label: string; data: T[]; keys?: string; currency?: string | null
  pagination?: { limit: number; offset: number; has_more: boolean } | null
}) {
  return <ChartCard title="Report data">
    <DataTable label={label} rows={data} columns={keys ? fieldsOf(keys) : undefined} currency={currency} sortable/>
    {pagination && <Pagination info={pagination} count={data.length}/>}
  </ChartCard>
}

function Warnings({ warnings }: { warnings?: string[] | null }) {
  return warnings?.length ? <p className="notice">{warnings.join(' ')}</p> : null
}

function Insight({ children }: { children: ReactNode }) {
  return <aside className="notice"><strong>Key insight</strong> · {children} <span className="muted">Synthetic dataset.</span></aside>
}

export function ActivityDashboard({ options }: Props) {
  const values = useFilters(options)
  const params = pick(values, common)
  const activity = useReport('/api/v1/activity', params)
  const weekdays = useReport('/api/v1/activity/weekdays', params, activity.isSuccess)
  return <Frame name="activity" label="User Activity" description="Daily activity, rolling reach, and session engagement in UTC."
    {...{ options, values, params }} fields={common}>
    <QueryState query={activity}>{({ data, warnings }) => {
      const latest = data.filter((row) => row.complete).at(-1)
      return <>
        <Warnings warnings={warnings}/>
        {latest && <><p className="dashboard-caption">Latest observed day · {latest.day}</p>
          <Metrics row={latest} rates={['dau_mau', 'wau_mau']} keys={[
            ['dau', 'DAU', 'Unique users with qualifying activity on this UTC day.'],
            ['wau', 'WAU', 'Unique active users in the trailing seven UTC days.'],
            ['mau', 'MAU', 'Unique active users in the trailing 30 UTC days.'],
            ['dau_mau', 'DAU / MAU', 'Daily active users divided by 30-day active users.'],
            ['wau_mau', 'WAU / MAU', 'Seven-day active users divided by 30-day active users.'],
            ['new_users', 'New users', 'Users registered on this UTC day.'],
            ['returning_users', 'Returning users', 'Active users registered before this UTC day.'],
            ['sessions', 'Sessions', 'Sessions started on this UTC day.'],
            ['mean_session_seconds', 'Mean session (s)', 'Mean duration of eligible sessions in seconds.'],
            ['median_session_seconds', 'Median session (s)', 'Median duration of eligible sessions in seconds.'],
          ]}/></>}
        <Trend name="Active users over time" rows={data} x="day" series={['dau', 'wau', 'mau']}/>
        <div className="dashboard-charts">
          <Trend name="Stickiness over time" rows={data} x="day" series={['dau_mau', 'wau_mau']} rate/>
          <Trend name="New and returning users" rows={data} x="day" series={['new_users', 'returning_users']}/>
          <Trend name="Sessions over time" rows={data} x="day" series={['sessions']}/>
          <Trend name="Session duration (seconds)" rows={data} x="day" series={['mean_session_seconds', 'median_session_seconds']}/>
          <QueryState query={weekdays}>{(report) => <Trend name="Mean DAU by weekday" rows={report.data.map((row) => ({
            ...row, day: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'][row.weekday - 1],
          }))} x="day" series={['mean_dau']} bar/>}</QueryState>
        </div>
        <Detail label="User Activity" data={data}/>
      </>
    }}</QueryState>
  </Frame>
}

export function FunnelsDashboard({ options }: Props) {
  const values = useFilters(options, { funnel: 'onboarding', mode: 'strict', conversion_window: '168' })
  const fields = [...common, 'funnel', 'mode', 'conversion_window']
  const params = pick(values, fields)
  const report = useReport('/api/v1/funnels', params)
  const channel = values.compare_channel
  const comparison = useReport('/api/v1/funnels', { ...params, acquisition_channel: channel },
    Boolean(channel && channel !== values.acquisition_channel))
  const custom = [
    choice('funnel', 'Funnel', 'onboarding', 'tasks', 'checkout', 'activation'),
    choice('mode', 'Counting mode', 'strict', 'independent'),
    { key: 'conversion_window', label: 'Window (hours)', min: 1, max: 2160 },
    { key: 'compare_channel', label: 'Compare channel',
      options: [{ value: '', label: 'No comparison' }, ...options.acquisition_channels.map(({ code, name }) => ({ value: code, label: name }))] },
  ]
  return <Frame name="funnels" label="Conversion Funnels" description="Step completion and loss within the applied entrance window."
    {...{ options, values, params, custom }} fields={common}>
    <p className="dashboard-caption">{values.mode === 'strict'
      ? 'Strict mode requires each step in order after entrance.'
      : 'Independent mode counts each stage after entrance regardless of stage order. Adjacent counts can increase.'}</p>
    {values.funnel === 'onboarding' && <p className="dashboard-caption">Onboarding is optional. Users can create a project without completing it.</p>}
    <QueryState query={report}>{({ data, warnings }) => {
      const loss = data.reduce<typeof data[number] | undefined>((largest, step) =>
        step.lost_users != null && step.lost_users > (largest?.lost_users ?? 0) ? step : largest, undefined)
      return <>
        <Warnings warnings={warnings}/>
        {loss && <Insight>Largest absolute step loss: {title(loss.stage)} ({decimal(loss.lost_users!)} users).</Insight>}
        <Trend name="Users by funnel stage" rows={data.map((row) => ({ ...row, stage: title(row.stage) }))}
          x="stage" series={['users']} bar highlight={loss ? title(loss.stage) : undefined}/>
        {channel && channel !== values.acquisition_channel && <QueryState query={comparison}>{(other) => {
          const primary = values.acquisition_channel || 'all_channels'
          return <Trend name="Overall conversion by channel" rows={data.map((row, i) => ({
            stage: title(row.stage), [primary]: row.overall_conversion, [channel]: other.data[i]?.overall_conversion,
          }))} x="stage" series={[primary, channel]} bar rate/>
        }}</QueryState>}
        <Detail label="Conversion Funnels" data={data}/>
      </>
    }}</QueryState>
  </Frame>
}

type Cell = ApiData<'/api/v1/retention'>['data'][number]
const offsets = { classic: [1, 7, 14, 30, 60, 90], week: Array.from({ length: 13 }, (_, i) => i),
  month: Array.from({ length: 7 }, (_, i) => i) }
type Matrix = keyof typeof offsets
const unit = { classic: 'D', week: 'W', month: 'M' }

export function CohortMatrix({ cells, matrix, count }: { cells: Cell[]; matrix: Matrix; count: boolean }) {
  const groups = new Map<string, { sample: Cell; cells: Map<number, Cell> }>()
  for (const cell of cells) {
    const key = cell.cohort + ' · ' + cell.segment
    if (!groups.has(key)) groups.set(key, { sample: cell, cells: new Map() })
    groups.get(key)!.cells.set(cell.period, cell)
  }
  if (!groups.size) return <EmptyState/>
  return <div className="table-scroll matrix-scroll" tabIndex={0} role="region" aria-label="Cohort Analysis">
    <table><thead><tr><th scope="col">Registration cohort</th><th scope="col">Size</th>
      {offsets[matrix].map((period) => <th scope="col" key={period}>{unit[matrix]}{period}</th>)}</tr></thead>
      <tbody>{[...groups].map(([key, group]) => <tr key={key}><th scope="row">{key}</th><td>{decimal(group.sample.cohort_size)}</td>
        {offsets[matrix].map((period) => {
          const cell = group.cells.get(period)
          const rate = number(cell?.retention)
          const state = !cell ? 'missing' : !cell.mature ? 'censored' : rate === null ? 'missing' : rate === 0 ? 'zero' : 'observed'
          const value = state === 'missing' ? '·' : state === 'censored' ? '—' :
            count ? decimal(cell?.returned_users ?? 0) : percent(rate!)
          const tooltip = state === 'observed' || state === 'zero'
            ? `${cell!.returned_users} returned of ${cell!.cohort_size} · ${percent(rate!)}`
            : state === 'censored' ? 'Incomplete observation window' : 'No observation'
          return <td key={period} className={'matrix-cell ' + state} data-level={rate == null ? undefined : Math.min(4, Math.ceil(rate * 4))}
            title={tooltip} aria-label={unit[matrix] + period + ': ' + tooltip}>{value}</td>
        })}
      </tr>)}</tbody>
    </table>
  </div>
}

export function CohortsDashboard({ options }: Props) {
  const values = useFilters(options, { cohort_period: 'month', split: 'none', display: 'percent' })
  const matrix = values.cohort_period === 'day' ? 'classic' : values.cohort_period === 'week' ? 'week' : 'month'
  const params = { ...pick(values, [...common, 'split', 'offset']), matrix,
    grain: matrix === 'classic' ? 'day' : undefined, limit: offsets[matrix].length * 12 }
  const report = useReport('/api/v1/retention', params)
  return <Frame name="retention" label="Cohort Analysis" description="Return activity across registration cohorts and complete observation windows."
    {...{ options, values, params }} fields={common} paged custom={[
      choice('cohort_period', 'Cohort period', 'day', 'week', 'month'), splits, choice('display', 'Show', 'percent', 'counts'),
    ]}>
    <ChartCard title="Cohort retention matrix" description="0 = observed with no returns · — = censored · · = no observation">
      <QueryState query={report}>{({ data, warnings, pagination }) => <>
        <Warnings warnings={warnings}/><CohortMatrix cells={data} matrix={matrix} count={values.display === 'counts'}/>
        {pagination && <Pagination info={pagination} count={data.length}/>}
      </>}</QueryState>
    </ChartCard>
  </Frame>
}

export function RetentionDashboard({ options }: Props) {
  const values = useFilters(options, { split: 'none', grain: 'month' })
  const fields = [...common, 'grain']
  const scoped = pick(values, [...fields, 'split'])
  const params = { ...scoped, matrix: 'classic', ...pick(values, ['offset']),
    retention_period: values.horizon_view, limit: 120 }
  const summary = useReport('/api/v1/retention/summary', scoped)
  const detail = useReport('/api/v1/retention', params)
  return <Frame name="retention" label="Retention" description="Compare exact-day returns for mature registration cohorts."
    {...{ options, values, params }} fields={fields} paged custom={[choice('split', 'Compare by', 'none', 'channel', 'onboarding'),
      { key: 'horizon_view', label: 'Retention horizon', options: [{ value: '', label: 'All horizons' },
        ...offsets.classic.map((day) => ({ value: String(day), label: 'D' + day }))] }]}>
    <QueryState query={summary}>{({ data: all }) => {
      const data = values.horizon_view ? all.filter((row) => String(row.period) === values.horizon_view) : all
      const groups = [...new Set(data.map((row) => row.segment))]
      const chart: Data[] = groups.map((segment) => {
        const rows = data.filter((row) => row.segment === segment)
        return { type: 'scatter', mode: 'lines+markers', name: title(segment), x: rows.map((row) => 'D' + row.period),
          y: rows.map((row) => number(row.retention)), customdata: rows.map((row) => row.cohort_size),
          hovertemplate: '%{x}: %{y:.2%}<br>Eligible users: %{customdata}<extra>%{fullData.name}</extra>', connectgaps: false }
      })
      return <ChartCard title="Return rate by horizon" description="Rates weight eligible cohort users. Onboarding groups use D0 activity and describe an association.">
        {groups.length === 1 && <Metrics row={Object.fromEntries(data.map((row) => [row.period, row.retention]))}
          keys={data.map((row) => [String(row.period), 'D' + row.period, 'Exact-day return rate among eligible cohort users.'])}
          rates={data.map((row) => String(row.period))}/>}
        {chart.length ? <Chart label="Return rate by horizon" data={chart} interactive layout={{ yaxis: { tickformat: '.0%' } }}/> : <EmptyState/>}
        <DataTable label="Retention horizons" rows={data} columns={fieldsOf('segment period eligible_cohorts cohort_size returned_users retention')} sortable/>
      </ChartCard>
    }}</QueryState>
    <QueryState query={detail}>{({ data, warnings, pagination }) => {
      const cohorts = [...new Set(data.map((cell) => cell.cohort))].slice(-3)
      const traces: Data[] = cohorts.flatMap((cohort) => [...new Set(data.filter((cell) => cell.cohort === cohort)
        .map((cell) => cell.segment))].map((segment): Data => {
        const rows = data.filter((cell) => cell.cohort === cohort && cell.segment === segment)
        return { type: 'scatter', mode: 'lines+markers', name: cohort + ' · ' + title(segment),
          x: rows.map((row) => 'D' + row.period), y: rows.map((row) => number(row.retention)),
          customdata: rows.map((row) => row.cohort_size), connectgaps: false,
          hovertemplate: '%{y:.2%}<br>Cohort size: %{customdata}<extra>%{fullData.name}</extra>' }
      }))
      return <><Warnings warnings={warnings}/>
        {traces.length > 0 && <ChartCard title="Compare cohorts on this page" description="Up to three latest cohort dates on the current page.">
          <Chart label="Compare cohorts on this page" data={traces} interactive layout={{ yaxis: { tickformat: '.0%' } }}/>
        </ChartCard>}
        <Detail label="Retention" data={data} pagination={pagination}/>
      </>
    }}</QueryState>
  </Frame>
}

export function ChurnDashboard({ options }: Props) {
  const values = useFilters(options, { churn_period: 'month',
    start_date: [options.observed_from ?? '', shiftDate(options.observed_through, -89)].sort().at(-1)! })
  const fields = [...common, 'currency']
  const params = pick(values, fields)
  const report = useReport('/api/v1/churn', params)
  const trend = useReport('/api/v1/churn/trend', { ...params, grain: values.churn_period })
  const rates = ['user_churn_rate', 'subscription_churn_rate', 'revenue_churn_rate']
  return <Frame name="churn" label="Churn" description="Behavioral inactivity, paid access loss, and lost opening recurring revenue."
    {...{ options, values, params }} fields={fields} custom={[choice('churn_period', 'Trend period', 'week', 'month')]}>
    <p className="dashboard-caption">Behavioral churn uses a 30-day inactivity window. Scheduled cancellations are shown separately from effective paid access ends.</p>
    <QueryState query={report}>{({ data, warnings, currency }) => <>
      <Warnings warnings={warnings}/>
      <Metrics row={data} rates={rates} keys={[
        ['user_churn_rate', 'User churn', 'Opening active users who leave the rolling 30-day active base.'],
        ['subscription_churn_rate', 'Subscriber churn', 'Opening paid users without paid access at period end.'],
        ['revenue_churn_rate', 'Revenue churn', 'Gross MRR lost from the opening customer base, including downgrades.'],
        ['user_base', 'Opening active users', 'Users active in the behavioral lookback at period start.'],
        ['churned_users', 'Churned users', 'Opening active users no longer active at period close.'],
        ['reactivated_users', 'Reactivated users', 'Previously active users who returned after the inactivity window.'],
        ['paid_access_ends', 'Ended paid subscriptions', 'Recorded effective endings of paid access.'],
        ['paid_base', 'Opening paid users', 'Users with paid access at period start.'],
        ['churned_subscribers', 'Churned subscribers', 'Opening paid users without paid access at period close.'],
      ]}/>
      <Detail label="Churn" data={[data]} currency={currency}/>
    </>}</QueryState>
    <QueryState query={trend}>{({ data }) => <div className="dashboard-charts">
      <Trend name="Churn rates by period" rows={data} x="start_date" series={rates} rate/>
      <Trend name="Churn and reactivation by period" rows={data} x="start_date" series={['churned_users', 'reactivated_users', 'churned_subscribers', 'reactivated_subscribers']}/>
    </div>}</QueryState>
  </Frame>
}

const rules: Record<string, string> = {
  'New Users': 'Registered fewer than seven days ago.',
  'Power Users': 'Recently active with at least eight active days in the last 30 days.',
  'Active Users': 'Recently active and below the power user threshold.',
  'At Risk': 'Recency is 7–13 days.',
  'Dormant Users': 'Recency is 14–29 days.',
  'Churned Users': 'Recency is 30 days or more.',
}

export function SegmentsDashboard({ options }: Props) {
  const values = useFilters(options)
  const scoped = pick(values, snapshot)
  const params = { ...scoped, ...pick(values, ['offset', 'limit', 'behavior']) }
  const summary = useReport('/api/v1/segments/summary', scoped)
  const members = useReport('/api/v1/segments', params)
  return <Frame name="segments" label="User Segments" description="Behavior groups and independent paying status at the selected snapshot."
    {...{ options, values, params }} fields={snapshot} paged custom={[{ key: 'behavior', label: 'Behavior segment',
      options: [{ value: '', label: 'All segments' }, ...Object.keys(rules).map((value) => ({ value, label: value }))] }]}>
    <QueryState query={summary}>{({ data, warnings }) => {
      const largest = highest(data, 'share')
      return <>
      <Warnings warnings={warnings}/>
      {largest && <Insight>{largest.behavior} is the largest behavior segment ({percent(largest.share)}).</Insight>}
      <div className="dashboard-charts">
        <Trend name="Behavior segment share" rows={data} x="behavior" series={['share']} rate bar/>
        <Trend name="Paying users by behavior" rows={data} x="behavior" series={['paying_users']} bar/>
      </div>
      <ChartCard title="Behavior rules" description="Rules apply in the listed order. Recency uses account age for users with no qualifying activity. Paying is a separate subscription status.">
        <DataTable label="Behavior rules and segment sizes" rows={Object.entries(rules).map(([behavior, rule]) => ({
          ...data.find((row) => row.behavior === behavior), behavior, rule,
        }))} columns={fieldsOf('behavior rule users share paying_users')} sortable/>
      </ChartCard>
      {data.some((row) => row.followup_users > 0) && <ChartCard title="Observed inactivity in the next 30 days"
        description={`Snapshot ${values.end_date}. Rates apply to users with a complete follow-up window and describe observed outcomes.`}>
        <DataTable label="Observed 30-day follow-up" rows={data}
          columns={fieldsOf('behavior followup_users no_activity_next_30 no_activity_rate_30')} sortable/>
      </ChartCard>}
      </>
    }}</QueryState>
    <QueryState query={members}>{({ data, pagination }) => <Detail label="User Segments" data={data} pagination={pagination}/>}</QueryState>
  </Frame>
}

export function AcquisitionDashboard({ options }: Props) {
  const matureEnd = shiftDate(options.observed_through, -90)
  const values = useFilters(options, { horizon: '90', as_of_date: shiftDate(options.observed_through, 1),
    end_date: matureEnd >= (options.observed_from ?? '') ? matureEnd : options.observed_through ?? '' })
  const params = pick(values, [...common, 'currency', 'horizon'])
  const report = useReport('/api/v1/acquisition', params)
  return <Frame name="acquisition" label="Acquisition" description="Compare registration volume and early product outcomes by acquisition channel."
    {...{ options, values, params }} fields={[...common, 'currency']} custom={[
      { key: 'horizon', label: 'Payment window (days)', min: 1, max: 365 },
      { key: 'ltv_group', label: 'Compare LTV by', options: [{ value: 'channel', label: 'Channel' }, { value: 'month', label: 'Cohort month' }] },
      { key: 'common_maturity', label: 'LTV cohort maturity', options: [{ value: 'false', label: 'By horizon' }, { value: 'true', label: 'Common 365-day sample' }] },
      choice('finance_metric', 'Financial charts', 'all', 'spend', 'cac', 'ltv', 'ratio'),
    ]}>
    <p className="dashboard-caption"><a href="#acquisition-finance">Jump to acquisition economics</a></p>
    <QueryState query={report}>{({ data, warnings }) => {
      const best = data.filter((row) => row.registrations > 0).every((row) => row.mature)
        ? highest(data, 'paid_conversion') : undefined
      return <>
      <Warnings warnings={warnings?.filter((warning) => !warning.startsWith('LTV is observed'))}/>
      {best && <Insight>{title(best.channel)} has the highest observed first-payment conversion ({percent(best.paid_conversion!)}).</Insight>}
      {data.some((row) => !row.mature) && <p className="notice">Some channels have incomplete follow-up for the applied payment window. Missing rates appear as gaps.</p>}
      <Trend name="Registrations by channel" rows={data} x="channel" series={['registrations']} bar/>
      <div className="dashboard-charts">
        <Trend name="Activation and first payment" rows={data} x="channel" series={['activation_d7', 'paid_conversion']} rate bar/>
        <Trend name="D7 and D30 retention" rows={data} x="channel" series={['retention_d7', 'retention_d30']} rate bar/>
      </div>
      <Detail label="Acquisition" data={data}
        keys="channel registrations registration_share activation_d7 paid_users paid_conversion retention_d7 retention_d30 horizon_days mature"/>
      <div id="acquisition-finance"><Suspense fallback={<LoadingSkeleton/>}>
        <AcquisitionFinance {...{ data, params, values }}/>
      </Suspense></div>
      </>
    }}</QueryState>
  </Frame>
}
