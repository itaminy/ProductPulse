import { CircleDollarSign } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import type { Data, Layout } from 'plotly.js'
import type { ApiData, Params } from '../api/client'
import { Chart } from '../components/charts/Chart'
import { PageHeader } from '../components/layout/PageHeader'
import { ChartCard, MetricCard } from '../components/ui/Cards'
import { DataTable } from '../components/ui/DataTable'
import { ExportButton } from '../components/ui/ExportButton'
import { Pagination } from '../components/ui/Pagination'
import { EmptyState, QueryState } from '../components/ui/States'
import { FilterBar } from '../features/filters/FilterBar'
import { common, pick, readFilters, snapshot, type Options } from '../features/filters/model'
import { useReport } from '../hooks/useReport'
import { useTheme } from '../hooks/theme'
import { decimal, money, percent, title } from '../utils/format'

const financeFields = [...common, 'currency']
const metricKeys = ['new_mrr', 'expansion_mrr', 'contraction_mrr', 'churned_mrr', 'reactivation_mrr'] as const
const rfmSegments = ['Champions', 'Loyal Customers', 'Potential Loyalists', 'New Customers', 'At Risk', 'Lost Customers']
type Row = Record<string, unknown>
type Movement = ApiData<'/api/v1/mrr'>['data'][number]
type Channels = ApiData<'/api/v1/acquisition'>['data']
const amount = (value: unknown) => value == null ? null : Number(value)
const labelOf = (key: string) => key === 'ltv_cac' ? 'LTV/CAC'
  : title(key).replace(/\b(Mrr|Arr|Cac|Ltv|Grr|Nrr|Arpu|Arppu)\b/g, (word) => word.toUpperCase())
const columns = (keys: string) => keys.split(' ').map((key) => ({ key, label: labelOf(key) }))

function ReportTable({ name, rows, currency, keys }: { name: string; rows: Row[]; currency: string; keys?: string }) {
  return <DataTable rows={rows} currency={currency} label={name} columns={keys ? columns(keys) : undefined} sortable/>
}

function Series({ name, rows, x, keys, currency, bar = false, rates = false }: {
  name: string; rows: Row[]; x: string; keys: readonly string[]; currency?: string; bar?: boolean; rates?: boolean
}) {
  const horizontal = bar && ['channel', 'segment'].includes(x)
  const labels = rows.map((row) => String(row[x]))
  const data = keys.map((key): Data => ({
    name: labelOf(key), x: horizontal ? rows.map((row) => amount(row[key])) : labels,
    y: horizontal ? labels : rows.map((row) => amount(row[key])),
    ...(bar ? { type: 'bar', orientation: horizontal ? 'h' : 'v' } : { type: 'scatter', mode: 'lines+markers', connectgaps: false }),
    customdata: rows.map((row) => row[key] == null ? 'Unavailable' : currency ? money(String(row[key]), currency, true)
      : rates ? percent(String(row[key])) : decimal(String(row[key]), 0, 2)),
    hovertemplate: (horizontal ? '%{y}' : '%{x}') + '<br>%{customdata}<extra>%{fullData.name}</extra>',
  }))
  const valueAxis: Partial<Layout>['yaxis'] = rates ? { tickformat: '.0%' } : currency ? { ticksuffix: ' ' + currency } : {}
  return <ChartCard title={name}>{rows.some((row) => keys.some((key) => row[key] != null))
    ? <Chart label={name} data={data} interactive layout={horizontal
      ? { xaxis: { ...valueAxis, showgrid: true }, yaxis: { autorange: 'reversed', showgrid: false },
        height: 300, margin: { t: 20, r: 16, b: 56, l: 102 }, barmode: 'group', showlegend: keys.length > 1 }
      : { yaxis: valueAxis, xaxis: bar ? { tickangle: -25 } : {}, barmode: 'group' }}/>
    : <EmptyState>No complete observations match these filters.</EmptyState>}</ChartCard>
}

function Indicators({ row, currency, keys, counts = [], ratios = [] }: {
  row: Row; currency: string; keys: readonly string[]; counts?: string[]; ratios?: string[]
}) {
  return <div className="dashboard-metrics">{keys.map((key, index) => <MetricCard key={key}
    label={key === 'closing_mrr' ? 'MRR' : key === 'paid_subscriptions' ? 'Active Paid Subscriptions' : labelOf(key)}
    value={row[key] == null ? null : String(row[key])} description={descriptions[key] ?? labelOf(key)}
    kind={counts.includes(key) ? 'number' : ratios.includes(key) ? 'percent' : 'money'}
    currency={currency} accent={index % 2 ? 'wine' : 'blue'} icon={CircleDollarSign}/>)}</div>
}

const descriptions: Record<string, string> = {
  closing_mrr: 'Monthly recurring run rate at the end of the selected interval.',
  arr: 'Closing MRR multiplied by twelve.',
  paid_subscriptions: 'Paid active subscriptions in the selected currency at the snapshot.',
  arpu: 'Period net cash per active user.',
  arppu: 'Period net cash per buyer with a successful charge.',
  refund_rate: 'Refund cash divided by gross cash in the selected period.',
  payment_failure_rate: 'Failed attempts divided by successful and failed attempts, across all currencies.',
  grr: 'Closing MRR of opening payers, capped for each payer at opening MRR, divided by opening MRR.',
  nrr: 'Closing MRR from opening payers divided by their opening MRR.',
}

function MoneyTabs({ movement }: { movement: boolean }) {
  const [search] = useSearchParams()
  return <div className="subtabs">
    <Link to={{ pathname: '/revenue', search: search.toString() }} aria-current={!movement ? 'page' : undefined}>Revenue</Link>
    <Link to={{ pathname: '/mrr', search: search.toString() }} aria-current={movement ? 'page' : undefined}>MRR movement</Link>
  </div>
}

export function MrrWaterfall({ row, currency }: { row: Movement; currency: string }) {
  const { theme } = useTheme()
  const keys = ['opening_mrr', ...metricKeys, 'closing_mrr'] as const
  let position = 0
  // The API owns signed movement and reconciliation. Bases only position the bars.
  const base = keys.map((key) => {
    const start = key === 'closing_mrr' ? 0 : position
    position += Number(row[key])
    return start
  })
  const bar: Data = { type: 'bar', x: keys.map(labelOf), y: keys.map((key) => Number(row[key])), base,
    marker: { color: keys.map((key) => key === 'opening_mrr' || key === 'closing_mrr'
      ? theme === 'dark' ? '#895061' : '#2D4159'
      : Number(row[key]) < 0 ? '#78244C' : '#0677A1'), line: { color: theme === 'dark' ? '#d38d9f' : '#895061', width: 1 } },
    customdata: keys.map((key) => money(row[key], currency, true)),
    hovertemplate: '%{x}<br>%{customdata}<extra></extra>' }
  return <Chart label="MRR waterfall" data={[bar]} interactive
    layout={{ height: 340, margin: { t: 18, r: 16, b: 85, l: 66 }, xaxis: { type: 'category', tickangle: -35 },
      yaxis: { ticksuffix: ' ' + currency }, showlegend: false }}/>
}

export function RevenueDashboard({ options, movement = false }: { options: Options; movement?: boolean }) {
  const [search, setSearch] = useSearchParams()
  const values = readFilters(search, options)
  const params = pick(values, financeFields)
  const currency = values.currency
  const mrrParams = { ...params, grain: 'month' }
  const mrr = useReport('/api/v1/mrr', mrrParams)
  const cash = useReport('/api/v1/revenue', params, !movement)
  const cashTrend = useReport('/api/v1/cash-trend', params, !movement)
  const plans = useReport('/api/v1/plan-mix', params, !movement)
  const plan = search.get('plan') || undefined
  const planParams = { ...params, plan }
  const selectedPlans = useReport('/api/v1/plan-mix', planParams, !movement && Boolean(plan))
  const subscriptions = useReport('/api/v1/subscription-activity', params, !movement)
  const setLocal = (key: string, value: string) => setSearch((previous) => {
    const next = new URLSearchParams(previous)
    if (value) next.set(key, value)
    else next.delete(key)
    return next
  })
  return <>
    <PageHeader title={movement ? 'Recurring Revenue' : 'Revenue'}
      description={movement ? 'Reconcile opening and closing MRR and follow the opening paid base.'
        : 'Subscription run rate and cash flows in the selected currency.'}>
      <ExportButton report={movement ? 'mrr' : 'revenue'} params={movement ? mrrParams : params}/>
    </PageHeader>
    <MoneyTabs movement={movement}/>
    <FilterBar values={values} options={options} fields={financeFields}/>
    <QueryState query={mrr}>{({ data: rows }) => {
      const closing = rows.at(-1)
      const selected = rows.find((row) => row.period_start === search.get('movement_month')) ?? closing
      if (!closing || !selected) return <EmptyState/>
      const negative = rows.filter((row) => Number(row.net_mrr_change) < 0)
        .reduce<Movement | undefined>((lowest, row) => !lowest || Number(row.net_mrr_change) < Number(lowest.net_mrr_change) ? row : lowest, undefined)
      const increases = metricKeys.filter((key) => Number(selected[key]) > 0).sort((a, b) => Number(selected[b]) - Number(selected[a]))
      const decreases = metricKeys.filter((key) => Number(selected[key]) < 0).sort((a, b) => Number(selected[a]) - Number(selected[b]))
      return <>
        <h2 className="financial-heading">{movement ? 'Monthly MRR movement' : 'Subscription snapshot'}</h2>
        <p className="dashboard-caption">State immediately before {closing.period_end_exclusive} UTC. GRR and NRR on this view describe the closing row’s monthly opening base.</p>
        <Indicators row={closing} keys={['closing_mrr', 'arr', 'paid_subscriptions', 'grr', 'nrr']} currency={currency}
          counts={['paid_subscriptions']} ratios={['grr', 'nrr']}/>
        {movement ? <>
          <ChartCard title="MRR waterfall" description="Contraction and churn are signed decreases. Same-month recovery of an opening payer appears in closing-base retention.">
            <label className="filter-field finance-control"><span>Movement month</span><select value={selected.period_start}
              onChange={(event) => setLocal('movement_month', event.target.value)}>
              {rows.map((row) => <option key={row.period_start} value={row.period_start}>{row.period_start.slice(0, 7)}</option>)}</select></label>
            <MrrWaterfall row={selected} currency={currency}/>
            <ReportTable name="Selected month movements" rows={[selected]} keys={'opening_mrr ' + metricKeys.join(' ') + ' closing_mrr reconciled'} currency={currency}/>
          </ChartCard>
          {(negative || increases.length > 0 || decreases.length > 0) && <p className="notice"><strong>Key insights</strong> ·{' '}
            {increases[0] && <>Largest increase in selected month: {labelOf(increases[0])} ({money(selected[increases[0]], currency)}). </>}
            {decreases[0] && <>Largest decrease in selected month: {labelOf(decreases[0])} ({money(selected[decreases[0]], currency)}). </>}
            {negative && <>Largest monthly decline: {money(negative.net_mrr_change, currency)} in {negative.period_start.slice(0, 7)}. </>}
            Synthetic dataset.</p>}
          <Series name="Monthly MRR components" rows={rows} x="period_start" keys={metricKeys} currency={currency} bar/>
          <Series name="Opening-base retention" rows={rows} x="period_start" keys={['grr', 'nrr']} rates/>
        <ChartCard title="Recurring revenue detail"><ReportTable name="Recurring Revenue" rows={rows} currency={currency}/></ChartCard>
        </> : null}
      </>
    }}</QueryState>
    {!movement && <>
      <h2 className="financial-heading">Cash flows for the selected period</h2>
      <p className="dashboard-caption">Cash flow reflects successful charges and posted refunds. Payment attempts span all currencies.</p>
      <QueryState query={cash}>{({ data }) => <Indicators row={data} currency={currency}
        keys={['gross_cash', 'net_cash', 'refunds', 'arpu', 'arppu', 'refund_rate', 'payment_failure_rate']}
        ratios={['refund_rate', 'payment_failure_rate']}/>}</QueryState>
      <QueryState query={mrr}>{({ data: rows }) => <>
        <div className="dashboard-charts">
          <Series name="Monthly recurring revenue" rows={rows} x="period_start" keys={['closing_mrr']} currency={currency}/>
          <Series name="Annual recurring revenue run rate" rows={rows} x="period_start" keys={['arr']} currency={currency}/>
          <Series name="Active paid subscriptions" rows={rows} x="period_start" keys={['paid_subscriptions']}/>
        </div>
        <ChartCard title="Recurring revenue detail"><ExportButton report="mrr" params={mrrParams}/>
          <ReportTable name="Recurring Revenue" rows={rows} currency={currency}/></ChartCard>
      </>}</QueryState>
      <QueryState query={cashTrend}>{({ data }) => <>
        <div className="dashboard-charts">
          <Series name="Monthly cash flows" rows={data} x="start_date" keys={['gross_cash', 'net_cash', 'refunds']} currency={currency}/>
          <Series name="Successful and failed payments" rows={data} x="start_date"
            keys={['successful_attempts_all_currencies', 'failed_attempts_all_currencies']} bar/>
          <Series name="Full and partial refunds" rows={data} x="start_date" keys={['full_refunds', 'partial_refunds']} bar/>
        </div>
        <ChartCard title="Cash flow detail"><ExportButton report="cash-trend" params={params}/>
          <ReportTable name="Revenue" rows={data} currency={currency}/></ChartCard>
      </>}</QueryState>
      <QueryState query={plans}>{({ data: choices }) => <>
        <ChartCard title="Paid subscriptions by historical plan" description="Plan filter applies to this snapshot section. Prices use each subscription’s recorded version.">
          <label className="finance-control filter-field"><span>Plan</span><select value={plan ?? ''}
            onChange={(event) => setLocal('plan', event.target.value)}>
            <option value="">All plans</option>
            {[...new Map(choices.map((row) => [row.plan, row.plan_name]))].map(([code, name]) =>
              <option key={code} value={code}>{name}</option>)}
          </select></label>
          <ExportButton report="plan-mix" params={planParams}/>
          <QueryState query={plan ? selectedPlans : plans}>{({ data }) => {
            const rows = data.map((row) => ({ ...row, version: row.plan_name + ' · v' + row.plan_version_id }))
            return <><div className="dashboard-charts">
              <Series name="Paid subscriptions by plan version" rows={rows} x="version" keys={['paid_subscriptions']} bar/>
              <Series name="MRR by plan version" rows={rows} x="version" keys={['mrr']} currency={currency} bar/>
            </div><ReportTable name="Plan snapshot detail" rows={data} currency={currency}/></>
          }}</QueryState>
        </ChartCard>
      </>}</QueryState>
      <QueryState query={subscriptions}>{({ data }) => <>
        <SubscriptionCharts rows={data}/>
        <ChartCard title="Subscription movements">
          <ExportButton report="subscription-activity" params={params}/>
          <ReportTable name="Monthly subscription movements" rows={data.filter((row) => !row.plan_detail)} currency={currency}
            keys="month movement events users"/>
        </ChartCard>
        <ChartCard title="Paid plan transitions" description="Counts of changes between distinct paid plans. Users are distinct within each displayed cell.">
          <TransitionMatrix rows={data} month={search.get('transition_month') ?? ''} select={(month) => setLocal('transition_month', month)}/>
          <ReportTable name="Paid plan transitions" rows={data.filter((row) => row.plan_detail && ['upgrade', 'downgrade', 'lateral'].includes(row.movement))}
            currency={currency} keys="month from_plan to_plan movement events users"/>
        </ChartCard>
      </>}</QueryState>
    </>}
  </>
}

function SubscriptionCharts({ rows }: { rows: ApiData<'/api/v1/subscription-activity'>['data'] }) {
  const totals = rows.filter((row) => !row.plan_detail)
  const months = [...new Set(totals.map(({ month }) => month))]
  const lookup = new Map(totals.map((row) => [row.month + row.movement, row.events]))
  const measures = ['new', 'renewal', 'upgrade', 'downgrade', 'ended', 'reactivated']
  const data = months.map((month) => ({ month, ...Object.fromEntries(measures.map((key) => [key, lookup.get(month + key) ?? 0])) }))
  return <Series name="Subscription event counts" rows={data} x="month" keys={measures} bar/>
}

function TransitionMatrix({ rows, month, select }: {
  rows: ApiData<'/api/v1/subscription-activity'>['data']; month: string; select: (month: string) => void
}) {
  const changes = rows.filter((row) => row.plan_detail && row.from_plan && row.to_plan &&
    ['upgrade', 'downgrade', 'lateral'].includes(row.movement))
  const months = [...new Set(changes.map((row) => row.month))]
  const selected = months.includes(month) ? month : months.at(-1)
  if (!selected) return <EmptyState/>
  const visible = changes.filter((row) => row.month === selected)
  const plans = [...new Set(visible.flatMap((row) => [row.from_plan!, row.to_plan!]))].sort()
  const maximum = Math.max(1, ...visible.map((row) => row.events))
  return <>
    <label className="filter-field finance-control"><span>Transition month</span>
      <select onChange={(event) => select(event.target.value)} value={selected}>
        {months.map((value) => <option key={value} value={value}>{value.slice(0, 7)}</option>)}
      </select>
    </label>
    <div className="table-scroll matrix-scroll" role="region" aria-label="Paid plan transition matrix" tabIndex={0}>
      <table><thead><tr><th scope="col">From / To</th>{plans.map((plan) => <th key={plan} scope="col">{title(plan)}</th>)}</tr></thead>
        <tbody>{plans.map((from) => <tr key={from}><th scope="row">{title(from)}</th>{plans.map((to) => {
          const row = visible.find((row) => row.from_plan === from && row.to_plan === to)
          return <td key={to} title={row ? `${row.events} events · ${row.users} users` : 'No transitions'}
            className="matrix-cell observed" data-level={Math.ceil((row?.events ?? 0) / maximum * 4)}>{row?.events ?? 0}</td>
        })}</tr>)}</tbody>
      </table>
    </div>
  </>
}

export function AcquisitionFinance({ data, params, values }: { data: Channels; params: Params; values: Record<string, string> }) {
  const currency = values.currency
  const ltvParams = { ...params, group_by: values.ltv_group || 'channel', common_maturity: values.common_maturity || 'false' }
  const trendParams = { ...params, group_by: 'monthly_channel' }
  const ltv = useReport('/api/v1/cohort-ltv', ltvParams)
  const trend = useReport('/api/v1/cohort-ltv', trendParams)
  const best = (key: 'observed_ltv' | 'cac' | 'ltv_cac', smallest = false) => data.filter((row) => row[key] !== null)
    .reduce<Channels[number] | undefined>((winner, row) => !winner ||
      (smallest ? Number(row[key]) < Number(winner[key]) : Number(row[key]) > Number(winner[key])) ? row : winner, undefined)
  const topLtv = best('observed_ltv')
  const lowCac = best('cac', true)
  const topRatio = best('ltv_cac')
  const rows = data.map((row) => ({ ...row, channel: title(row.channel) }))
  const focuses: Record<string, string[]> = {
    spend: ['marketing_spend', 'gross_cash', 'net_cash'], cac: ['cac'], ltv: ['observed_ltv'], ratio: ['ltv_cac'],
  }
  const visible = values.finance_metric && values.finance_metric !== 'all' ? [values.finance_metric] : Object.keys(focuses)
  return <section className="financial-section" aria-label="Acquisition finance">
    <h2 className="financial-heading">Acquisition economics</h2>
    <p className="dashboard-caption">Observed cash per registration and comparable cohort cash-to-spend ratios. Country filters leave spend and CAC unavailable.</p>
    {(topLtv || lowCac || topRatio) && <p className="notice"><strong>Key insights</strong> · Complete results only.{' '}
      {topLtv && <>Highest observed LTV: {title(topLtv.channel)} ({money(topLtv.observed_ltv!, currency)}). </>}
      {lowCac && <>Lowest defined CAC: {title(lowCac.channel)} ({money(lowCac.cac!, currency)}). </>}
      {topRatio && <>Highest comparable LTV/CAC: {title(topRatio.channel)} ({decimal(topRatio.ltv_cac!, 2, 2)}×). </>}
      Synthetic dataset.</p>}
    <div className="dashboard-charts finance-pairs">{visible.filter((key) => key in focuses).map((key) =>
      <Series key={key} name={key === 'spend' ? 'Spend and cohort cash' : labelOf(focuses[key][0]) + ' by channel'}
        rows={rows} x="channel" keys={focuses[key]} currency={key === 'ratio' ? undefined : currency} bar/>)}</div>
    <ChartCard title="Channel unit economics"><ExportButton report="acquisition" params={params}/>
      <ReportTable name="Channel unit economics" rows={data} currency={currency}
        keys="channel registrations marketing_spend cost_per_registration qualifying_payers cac observed_ltv ltv_cac gross_cash net_cash mature"/>
    </ChartCard>
    <QueryState query={trend}>{({ data }) => {
      const groups = [...new Set(data.map((row) => row.channel))]
      const traces: Data[] = groups.map((channel) => {
        const months = data.filter((row) => row.channel === channel)
        return { type: 'scatter', mode: 'lines+markers', name: title(channel), x: months.map((row) => row.month),
          y: months.map((row) => amount(row.cac)), connectgaps: false,
          customdata: months.map((row) => row.cac == null ? 'Unavailable' : money(row.cac, currency, true)),
          hovertemplate: '%{x}: %{customdata}<extra>%{fullData.name}</extra>' }
      })
      return <ChartCard title="CAC by registration month" description={values.horizon + '-day payer window, using each cohort month’s marketing spend.'}>
        {data.some((row) => row.cac != null) ? <Chart data={traces} label="CAC by registration month" interactive
          layout={{ yaxis: { ticksuffix: ' ' + currency } }}/> : <EmptyState/>}
        <ExportButton report="cohort-ltv" params={trendParams}/>
      </ChartCard>
    }}</QueryState>
    <QueryState query={ltv}>{({ data }) => {
      const groupKey = (row: typeof data[number]) => row.month ?? title(row.channel)
      const groups = [...new Set(data.map(groupKey))]
      const traces: Data[] = groups.map((group) => {
        const horizons = data.filter((row) => groupKey(row) === group)
        return { type: 'scatter', mode: 'lines+markers', name: group, x: horizons.map((row) => row.horizon_days),
          y: horizons.map((row) => amount(row.observed_ltv)), connectgaps: false,
          customdata: horizons.map((row) => [row.registrations, row.observed_ltv == null ? 'Incomplete' : money(row.observed_ltv, currency, true)]),
          hovertemplate: 'Day %{x}<br>%{customdata[1]} per registration<br>Registrations: %{customdata[0]}<extra>%{fullData.name}</extra>' }
      })
      return <ChartCard title="Cumulative cohort LTV" description="Net cash per registration at D30, D60, D90, D180 and D365. Common maturity includes the same 365-day-observable registration dates at every horizon.">
        {data.some((row) => row.mature) ? <Chart label="Cumulative cohort LTV" data={traces} interactive
          layout={{ xaxis: { tickvals: [30, 60, 90, 180, 365], ticksuffix: ' d' }, yaxis: { ticksuffix: ' ' + currency } }}/> : <EmptyState/>}
        <p className="dashboard-caption finance-control">Cash coverage marks the first elapsed day when cumulative cohort net cash reached positive attributed spend. Later refunds may reverse coverage.</p>
        <ExportButton report="cohort-ltv" params={ltvParams}/>
        <ReportTable name="Cohort LTV and cash coverage" rows={data} currency={currency}
          keys="month channel horizon_days registrations mature observed_ltv marketing_spend net_cash coverage_day coverage_status"/>
      </ChartCard>
    }}</QueryState>
  </section>
}

type RfmRows = ApiData<'/api/v1/rfm-summary'>['data']

export function RfmHeatmap({ data }: { data: RfmRows }) {
  const index = new Map(data.filter((row) => row.grain === 'heatmap').map((row) => [row.r_score + ':' + row.f_score, row.users]))
  const maximum = Math.max(1, ...index.values())
  const scores = [1, 2, 3]
  return <div className="table-scroll matrix-scroll" role="region" aria-label="Recency by frequency heatmap" tabIndex={0}>
    <table><thead><tr><th scope="col">Recency ↓ / Frequency →</th>{scores.map((score) => <th key={score} scope="col">F{score}</th>)}</tr></thead>
      <tbody>{scores.map((r) => <tr key={r}><th scope="row">R{r}</th>{scores.map((f) => {
        const users = index.get(r + ':' + f) ?? 0
        return <td key={f} title={`R${r} × F${f}: ${users} users`} className="matrix-cell observed"
          data-level={Math.ceil(users / maximum * 4)}>{decimal(users)}</td>
      })}</tr>)}</tbody>
    </table>
  </div>
}

export function RfmDashboard({ options }: { options: Options }) {
  const [search] = useSearchParams()
  const values = readFilters(search, options)
  const fields = [...snapshot, 'currency']
  const scoped = pick(values, [...fields, 'rfm_segment'])
  const params = { ...scoped, ...pick(values, ['offset', 'limit']) }
  const members = useReport('/api/v1/rfm', params)
  const summary = useReport('/api/v1/rfm-summary', scoped)
  const currency = values.currency
  return <>
    <PageHeader title="RFM Analysis" description="Purchase recency, successful charge frequency, and net cash by customer.">
      <ExportButton report="rfm" params={params} page/>
    </PageHeader>
    <div className="rfm-filters"><FilterBar values={values} options={options} fields={[...fields, 'rfm_segment']} custom={[{
      key: 'rfm_segment', label: 'RFM segment', options: [{ value: '', label: 'All RFM segments' },
        ...rfmSegments.map((value) => ({ value, label: value }))],
    }]}/></div>
    <p className="dashboard-caption">Fixed score bands preserve ties. Refunds reduce monetary value. Successful charges determine recency and frequency even if later refunded.</p>
    <QueryState query={summary}>{({ data }) => {
      if (!data.length) return <EmptyState/>
      const segments = data.filter((row) => row.grain === 'segment')
      const top = segments.reduce<RfmRows[number] | undefined>((winner, row) =>
        !winner || Number(row.monetary) > Number(winner.monetary) ? row : winner, undefined)
      const score = data.filter((row) => row.grain === 'score')
      const scatter: Data[] = segments.map(({ segment }) => {
        const combinations = score.filter((row) => row.segment === segment)
        return { type: 'scatter', mode: 'markers', name: segment ?? '', x: combinations.map((row) => Number(row.average_frequency)),
          y: combinations.map((row) => Number(row.average_monetary)), marker: { size: combinations.map((row) => 6 + 2 * Math.log2(row.users + 1)) },
          customdata: combinations.map((row) => [row.users, money(row.average_monetary, currency, true)]),
          hovertemplate: 'Mean charges: %{x:.2f}<br>Mean net cash: %{customdata[1]}<br>Users: %{customdata[0]}<extra>%{fullData.name}</extra>' }
      })
      const scores = [1, 2, 3].map((value) => ({
        score: String(value),
        recency: data.find((row) => row.grain === 'recency' && row.r_score === value)?.users ?? 0,
        frequency: data.find((row) => row.grain === 'frequency' && row.f_score === value)?.users ?? 0,
        monetary: data.find((row) => row.grain === 'monetary' && row.m_score === value)?.users ?? 0,
      }))
      return <>
        {top && <p className="notice"><strong>Key insight</strong> · {top.segment} contributes the most net cash in this selection ({money(top.monetary, currency)}). Synthetic dataset.</p>}
        <div className="dashboard-charts finance-pairs">
          <Series name="RFM score distribution" rows={scores} x="score" keys={['recency', 'frequency', 'monetary']} bar/>
          <ChartCard title="Recency × Frequency"><RfmHeatmap data={data}/></ChartCard>
          <Series name="Customers by RFM segment" rows={segments} x="segment" keys={['users']} bar/>
          <Series name="Net cash share by RFM segment" rows={segments} x="segment" keys={['cash_share']} bar rates/>
        </div>
        <ChartCard title="Frequency × Monetary" description="Each point represents a score combination. Size reflects the number of users.">
          <Chart label="Frequency × Monetary" data={scatter} interactive layout={{ yaxis: { ticksuffix: ' ' + currency } }}/>
        </ChartCard>
        <ChartCard title="RFM segment summary"><ExportButton report="rfm-summary" params={scoped}/>
          <ReportTable name="RFM segment summary" rows={segments} currency={currency} keys="segment users monetary cash_share"/>
        </ChartCard>
      </>
    }}</QueryState>
    <QueryState query={members}>{({ data, pagination }) => <ChartCard title="Customer detail">
      <ReportTable name="RFM Analysis" rows={data} currency={currency}/>
      {pagination && <Pagination info={pagination} count={data.length}/>}
    </ChartCard>}</QueryState>
  </>
}
