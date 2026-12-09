import { Activity, Banknote, CalendarPlus, CircleDollarSign, CreditCard, Gauge, Repeat2, Target, TrendingUp, UsersRound } from 'lucide-react'
import type { Data } from 'plotly.js'
import { useSearchParams } from 'react-router-dom'
import type { ApiData } from '../api/client'
import { Chart } from '../components/charts/Chart'
import { PageHeader } from '../components/layout/PageHeader'
import { ChartCard, MetricCard } from '../components/ui/Cards'
import { ExportButton } from '../components/ui/ExportButton'
import { EmptyState, QueryState } from '../components/ui/States'
import { FilterBar } from '../features/filters/FilterBar'
import { common, pick, readFilters, snapshot, type Options } from '../features/filters/model'
import { useReport } from '../hooks/useReport'
import { money, title } from '../utils/format'

const product = [
  ['users', 'Total Users', UsersRound, 'Registered users visible at period close.'],
  ['new_users', 'New Users', CalendarPlus, 'Registrations during the selected period.'],
  ['dau', 'Daily Active Users', Activity, 'Unique active users on the final reporting day.'],
  ['wau', 'Weekly Active Users', Activity, 'Unique active users over the final 7 complete days.'],
  ['mau', 'Monthly Active Users', Gauge, 'Unique active users over the final 30 complete days.'],
  ['stickiness', 'Stickiness', Repeat2, 'DAU divided by rolling MAU on the final day.'],
] as const
const revenue = [
  ['mrr', 'MRR', TrendingUp, 'Monthly recurring value of active paid subscriptions.', 'money'],
  ['arr', 'ARR', CircleDollarSign, 'Annualized recurring value at period close.', 'money'],
  ['active_paid_subscriptions', 'Active Paid Subscriptions', CreditCard, 'Active paid subscriptions across currencies.'],
  ['paid_conversion', 'Paid Conversion', Target, 'Share of mature registrations with a successful payment in 30 days.', 'percent'],
  ['retention', 'Retention · D7', Repeat2, 'Share of mature registrations active on day 7.', 'percent'],
  ['net_cash', 'Net Cash', Banknote, 'Successful charges less refunds in the selected period.', 'money'],
] as const
type OverviewBody = ApiData<'/api/v1/overview'>
const fields = [...common, 'currency']

function Kpis({ result }: { result: OverviewBody }) {
  const metrics = result.data.current.metrics
  return <>
    {!result.complete && <p className="notice">This reporting period is incomplete. Unavailable metrics are shown as a dash.</p>}
    <section className="kpi-section"><h2>Product health</h2><div className="metrics product-metrics">
      {product.map(([key, label, icon, description]) => <MetricCard key={key} label={label} icon={icon} description={description}
        kind={key === 'stickiness' ? 'percent' : 'number'} value={metrics[key]} change={result.data.relative_change[key]}/>)}
    </div></section>
    <section className="kpi-section"><h2>Monetization & retention</h2><div className="metrics revenue-metrics">
      {revenue.map(([key, label, icon, description, kind]) => <MetricCard key={key} label={label} icon={icon} description={description}
        kind={kind} value={metrics[key]} currency={result.currency ?? 'USD'} change={result.data.relative_change[key]} accent="blue"/>)}
    </div></section>
  </>
}

function line(name: string, x: string[], y: Array<number | string | null>, shape: 'solid' | 'dot' | 'dash' = 'solid'): Data {
  return { name, x, y: y.map((item) => item === null ? null : Number(item)), type: 'scatter', mode: 'lines',
    line: { width: 2, dash: shape, shape: 'linear' }, connectgaps: false, hovertemplate: '%{y:,}<extra>%{fullData.name}</extra>' }
}

export function Overview({ options }: { options: Options }) {
  const [search] = useSearchParams()
  const values = readFilters(search, options)
  const period = pick(values, common)
  const params = pick(values, fields)
  const hasDates = Boolean(values.start_date && values.end_date)
  const overview = useReport('/api/v1/overview', params, hasDates)
  const activity = useReport('/api/v1/activity', period, hasDates)
  const trend = useReport('/api/v1/mrr', { ...params, grain: 'month' }, hasDates)
  const funnel = useReport('/api/v1/funnels', { ...period, funnel: 'onboarding' }, hasDates)
  const segments = useReport('/api/v1/segments/summary', pick(values, snapshot), hasDates)
  return <>
    <PageHeader title="Overview" description="Track product health, engagement, and revenue across your reporting period.">
      {hasDates && <ExportButton report="overview" params={params}/>}
    </PageHeader>
    <FilterBar values={values} options={options} fields={fields}/>
    {!hasDates ? <EmptyState>Import a dataset or select a reporting period to view your metrics.</EmptyState> : <>
      <QueryState query={overview}>{(response) => <Kpis result={response}/>}</QueryState>
      <h2 className="analytics-heading">Performance trends</h2>
      <div className="chart-grid primary-charts">
        <ChartCard title="Active users" description="Daily, 7-day, and 30-day rolling unique users">
          <QueryState query={activity}>{({ data }) => data.some((row) => row.dau !== null) ?
            <Chart label="Active users over time" layout={{ xaxis: { type: 'date' }, yaxis: { title: { text: 'Users' } } }}
              data={([
                ['dau', 'DAU', 'dot'], ['wau', 'WAU', 'dash'], ['mau', 'MAU', 'solid'],
              ] as const).map(([key, name, dash]) => line(name, data.map((r) => r.day), data.map((r) => r[key]), dash))}/> :
            <EmptyState/>}</QueryState>
        </ChartCard>
        <ChartCard title="Recurring revenue" description={`Monthly closing MRR · ${values.currency}`}>
          <QueryState query={trend}>{({ data }) => data.length ?
            <Chart label="Monthly recurring revenue" layout={{ xaxis: { type: 'date' }, yaxis: { title: { text: values.currency } } }}
              data={[{ ...line('MRR', data.map((r) => r.period_start), data.map((r) => r.closing_mrr)),
                customdata: data.map((r) => money(r.closing_mrr, r.currency, true)),
                hovertemplate: '%{x|%b %Y}<br>%{customdata}<extra>MRR</extra>' }]}/> : <EmptyState/>}</QueryState>
        </ChartCard>
      </div>
      <div className="chart-grid secondary-charts">
        <ChartCard title="New users" description="Registrations by UTC day">
          <QueryState query={activity}>{({ data }) => data.some((r) => r.new_users !== null) ?
            <Chart label="New registrations over time" layout={{ xaxis: { type: 'date' }, yaxis: { title: { text: 'Users' } } }}
              data={[line('New users', data.map((r) => r.day), data.map((r) => r.new_users))]}/> : <EmptyState/>}</QueryState>
        </ChartCard>
        <ChartCard title="Onboarding funnel" description="Strict sequence · 7-day conversion window">
          <QueryState query={funnel}>{({ data }) => data.some((r) => r.users > 0) ?
            <Chart label="User counts by onboarding stage" layout={{ margin: { l: 85, b: 42, t: 8, r: 14 },
              yaxis: { autorange: 'reversed', tickfont: { size: 10 } }, xaxis: { title: { text: 'Users' } } }}
              data={[{ type: 'bar', orientation: 'h', name: 'Users', x: data.map((r) => r.users),
                y: data.map((r) => title(r.stage)), hovertemplate: '%{y}<br>%{x:,} users<extra></extra>' }]}/> : <EmptyState/>}</QueryState>
        </ChartCard>
        <ChartCard title="User segments" description="Behavioral distribution at period close">
          <QueryState query={segments}>{({ data }) => data.length ?
            <Chart label="Behavioral user segments" layout={{ margin: { t: 2, l: 8, r: 8, b: 70 },
              legend: { orientation: 'h', x: 0.5, xanchor: 'center', y: -0.08, font: { size: 9 } } }}
              data={[{ type: 'pie', hole: 0.65, labels: data.map((r) => r.behavior), values: data.map((r) => r.users),
                sort: false, textinfo: 'none', hovertemplate: '%{label}<br>%{value:,} users (%{percent})<extra></extra>' }]}/> :
            <EmptyState/>}</QueryState>
        </ChartCard>
      </div>
    </>}
  </>
}
