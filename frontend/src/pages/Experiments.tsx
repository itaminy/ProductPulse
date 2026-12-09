import { FlaskConical } from 'lucide-react'
import type { Data } from 'plotly.js'
import type { FormEvent, ReactNode } from 'react'
import { Link, NavLink, useParams, useSearchParams } from 'react-router-dom'
import type { ApiData } from '../api/client'
import { Chart } from '../components/charts/Chart'
import { PageHeader } from '../components/layout/PageHeader'
import { ChartCard, MetricCard } from '../components/ui/Cards'
import { DataTable } from '../components/ui/DataTable'
import { ExportButton } from '../components/ui/ExportButton'
import { EmptyState, QueryState } from '../components/ui/States'
import { pick } from '../features/filters/model'
import { useReport } from '../hooks/useReport'
import { decimal, percent, title } from '../utils/format'

type Experiment = ApiData<'/api/v1/experiments/{code}'>
type Comparison = Experiment['comparisons'][number]
type Field = { key: string; label: string; choices?: [string, string][]; input?: 'date' | 'number'; min?: number; max?: number; step?: string }
const analysisFields: Field[] = [
  { key: 'as_of', label: 'Analysis cutoff (UTC)', input: 'date' },
  { key: 'horizon', label: 'Observation horizon (days)', input: 'number', min: 1, max: 90 },
  { key: 'alpha', label: 'Significance level', input: 'number', min: .001, max: .25, step: '.001' },
]
const analysisKeys = analysisFields.map((item) => item.key)
const dash = '—'
const probability = (value: number | null | undefined) => value == null ? dash : value < .0001 ? '<0.0001' : value.toPrecision(4)
const effect = (value: number | null, unit: string) => value == null ? dash
  : unit === 'ratio' ? decimal(value * 100, 2, 2) + ' pp' : decimal(value, 2, 4) + ' ' + unit
const metricValue = (value: number | null, unit: string) => value == null ? dash
  : unit === 'ratio' ? percent(value) : decimal(value, 2, 4)
const interval = (row: Comparison) => row.ci_low == null || row.ci_high == null ? dash :
  `${effect(row.ci_low, row.unit)} to ${effect(row.ci_high, row.unit)}`

function Tabs() {
  return <nav className="subtabs" aria-label="Experiment tools">
    <NavLink to="/experiments" end>Experiments</NavLink><NavLink to="/experiments/sample-size">Sample size calculator</NavLink>
  </nav>
}

function AnalysisForm({ fields, initial = {}, calculator = false }: {
  fields: Field[]; initial?: Record<string, string>; calculator?: boolean
}) {
  const [search, setSearch] = useSearchParams()
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const next = new URLSearchParams(search)
    for (const field of fields) {
      const value = String(data.get(field.key) ?? '')
      if (value) next.set(field.key, value)
      else next.delete(field.key)
    }
    if (calculator) next.set('calculate', '1')
    setSearch(next)
  }
  return <form className="filter-bar" onSubmit={submit} key={search.toString()}
    aria-label={calculator ? 'Sample size inputs' : 'Experiment analysis filters'}>
    <div className="filter-controls">
      {fields.map((field) => <label className="filter-field" key={field.key}><span>{field.label}</span>
        {field.choices ? <select name={field.key} defaultValue={search.get(field.key) ?? initial[field.key] ?? ''}>
          {field.choices.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select> : <input name={field.key} type={field.input === 'date' ? 'text' : 'number'} min={field.min} max={field.max}
          placeholder={field.input === 'date' ? 'YYYY-MM-DD' : field.key === 'horizon' ? 'Protocol default' : undefined}
          pattern={field.input === 'date' ? '[0-9]{4}-[0-9]{2}-[0-9]{2}' : undefined}
          step={field.step ?? '1'} required={calculator && field.key !== 'daily'}
          defaultValue={search.get(field.key) ?? initial[field.key] ?? ''}/>}
      </label>)}
      <button type="submit" className="button primary">{calculator ? 'Calculate sample size' : 'Apply filters'}</button>
    </div>
  </form>
}

function Cards({ metrics }: { metrics: [string, number | null, string][] }) {
  return <div className="dashboard-metrics">{metrics.map(([label, value, description], index) =>
    <MetricCard key={label} label={label} value={value} description={description} icon={FlaskConical} accent={index % 2 ? 'wine' : 'blue'}/>)}
  </div>
}

export function ExperimentOverview() {
  const [search] = useSearchParams()
  const params = pick(Object.fromEntries(search), analysisKeys)
  const query = useReport('/api/v1/experiments', params)
  return <>
    <PageHeader title="A/B Testing" description="Compare randomized experiments and audit the evidence before making decisions."/>
    <Tabs/>
    {(search.has('country') || search.has('acquisition_channel')) && <p className="notice">Experiment analysis uses the full randomized population. Country and channel filters apply to product reports.</p>}
    <QueryState query={query}>{(all) => {
      const primary = [...new Set(all.flatMap((row) => row.primary_metric ?? []))].sort()
      const arms = [...new Set(all.flatMap((row) => row.variants.map((arm) => arm.variant)))].sort()
      const visible = all.filter((row) => ['experiment', 'status', 'metric', 'variant'].every((key) => {
        const selected = search.get(key)
        if (!selected) return true
        if (key === 'experiment') return row.code === selected
        if (key === 'status') return row.status === selected
        if (key === 'metric') return row.primary_metric === selected
        return row.variants.some((arm) => arm.variant === selected)
      }))
      const comparisonRows = visible.flatMap((row) => {
        const candidates = row.comparisons.filter((item) => !search.get('variant') || [item.control, item.treatment].includes(search.get('variant')!))
        return (candidates.length ? candidates : [null]).map((comparison) => ({
          ...row, comparison, control: comparison?.control ?? row.variants.find((arm) => arm.is_control)?.variant,
          treatment: comparison?.treatment, sample: comparison ? comparison.control_n + comparison.treatment_n : null,
          effect: comparison?.effect, uplift: comparison?.uplift, p: comparison?.adjusted_p, result: comparison?.result,
          ci_low: comparison?.ci_low,
        }))
      })
      return <>
        <AnalysisForm initial={{ as_of: all[0]?.as_of.slice(0, 10) ?? '', alpha: '0.05' }} fields={[
          { key: 'experiment', label: 'Experiment', choices: [['', 'All experiments'], ...all.map((row): [string, string] => [row.code, row.title])] },
          { key: 'status', label: 'Experiment status', choices: [['', 'All statuses'], ...['running', 'completed', 'scheduled'].map((value): [string, string] => [value, title(value)])] },
          { key: 'metric', label: 'Primary metric', choices: [['', 'All metrics'], ...primary.map((value): [string, string] => [value, value])] },
          { key: 'variant', label: 'Variant', choices: [['', 'All variants'], ...arms.map((value): [string, string] => [value, title(value)])] },
          ...analysisFields,
        ]}/>
        <Cards metrics={[
          ['Total Experiments', visible.length, 'Experiments matching the display filters.'],
          ['Running Experiments', visible.filter((row) => row.status === 'running').length, 'Recruitment was running at the cutoff.'],
          ['Completed Experiments', visible.filter((row) => row.status === 'completed').length, 'Recruitment ended at or before the cutoff.'],
          ['Total Assignments', visible.reduce((sum, row) => sum + row.assignments, 0), 'Assignments across experiments. People can appear in multiple experiments.'],
          ['Experiments with Significant Results', visible.filter((row) => !row.provisional && !row.quality_issue &&
            row.comparisons.some((result) => result.result.startsWith('Significant '))).length,
          'Completed, mature experiments with a significant primary result supported by its confidence interval.'],
          ['Experiments with Data Quality Issues', visible.filter((row) => row.quality_issue).length, 'Experiments with material design or data issues.'],
        ]}/>
        <div className="experiment-catalog"><ChartCard title="Experiment results" description="One row per primary comparison. Filters change which studies or comparisons appear. Synthetic dataset.">
          <DataTable label="Experiment catalog" rows={comparisonRows} sortable columns={[
            { key: 'title', label: 'Experiment Name', render: (row) => <Link to={{
              pathname: '/experiments/' + row.code, search: new URLSearchParams(Object.entries(params).map(([key, value]) => [key, String(value)])).toString(),
            }}>{row.title}</Link> },
            { key: 'status' }, { key: 'primary_metric' },
            { key: 'effect', label: 'Absolute Effect', render: (row) => effect(row.effect ?? null, 'ratio') },
            { key: 'ci_low', label: 'Confidence Interval', render: (row) => row.comparison ? interval(row.comparison) : dash },
            { key: 'p', label: 'Adjusted p-value', render: (row) => probability(row.p) },
            { key: 'result', render: (row) => <>{row.result ?? 'Unavailable'}{row.provisional && ' · Preliminary'}</> },
            { key: 'uplift', label: 'Relative Uplift', render: (row) => row.uplift == null ? dash : percent(row.uplift) },
            { key: 'hypothesis' },
            { key: 'start', label: 'Start Date', render: (row) => <time dateTime={row.start} title={row.start}>{row.start.slice(0, 10)}</time> },
            { key: 'end', label: 'End Date', render: (row) => row.end ? <time dateTime={row.end} title={row.end}>{row.end.slice(0, 10)}</time> : dash },
            { key: 'control', label: 'Control Variant' }, { key: 'treatment', label: 'Treatment Variant' },
            { key: 'sample', label: 'Sample Size' },
          ]}/>
        </ChartCard></div>
      </>
    }}</QueryState>
  </>
}

function Section({ id, children }: { id: string; children: ReactNode }) {
  return <div id={id} className="experiment-section">{children}</div>
}

export function ExperimentDetail() {
  const { code = '' } = useParams()
  const [search] = useSearchParams()
  const params = pick(Object.fromEntries(search), analysisKeys)
  const endpoint = `/api/v1/experiments/${encodeURIComponent(code)}` as '/api/v1/experiments/{code}'
  const query = useReport(endpoint, params, Boolean(code))
  return <>
    <QueryState query={query}>{(data) => {
      const displayed = data.comparisons.filter((row) => !search.get('variant') || row.treatment === search.get('variant'))
      const primary = displayed.filter((row) => row.role === 'primary')
      const comparison = primary[0]
      const relevantArms = data.variants.filter((arm) => arm.is_control || !search.get('variant') || arm.variant === search.get('variant'))
      return <>
        <PageHeader title={data.title} description={data.hypothesis ?? 'Experiment analysis'}>
          <ExportButton report="experiment" experiment={code} params={params}/>
        </PageHeader>
        <Tabs/>
        <AnalysisForm initial={{ as_of: data.as_of.slice(0, 10), alpha: String(data.alpha) }} fields={[...analysisFields, {
          key: 'variant', label: 'Treatment display', choices: [['', 'All treatments'], ...data.variants
            .filter((arm) => !arm.is_control).map((arm): [string, string] => [arm.variant, title(arm.variant)])],
        }]}/>
        <ChartCard title="Experiment design">
          <dl className="experiment-design">{Object.entries({
            Status: title(data.status), 'Randomization unit': data.unit, 'Primary metric': data.primary_metric,
            'Start (UTC)': data.start.slice(0, 10), 'End (UTC)': data.end?.slice(0, 10), 'Analysis cutoff': data.as_of.slice(0, 10),
            'Observation horizon': data.horizon === 0 ? 'Immediate outcome' : data.horizon == null ? null : data.horizon + ' days',
            'Significance level': data.alpha, 'Confidence level': percent(1 - data.alpha),
          }).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value ?? dash}</dd></div>)}</dl>
        </ChartCard>
        <ChartCard title="Experiment conclusion">
          <div className="experiment-copy">
            {primary.map((row) => <p key={row.treatment}><strong>{title(row.treatment)} · {row.result}</strong>{' '}
              Effect {effect(row.effect, row.unit)} ({interval(row)}), relative uplift {row.uplift == null ? dash : percent(row.uplift)},
              adjusted p {probability(row.adjusted_p)}.</p>)}
            {!comparison && <p>Primary comparison unavailable.</p>}
            <p>{data.quality_issue ? 'Investigate the data quality findings before making a decision.'
              : data.provisional ? 'Wait for completed recruitment and follow-up before making a decision.'
              : data.exploratory ? 'Validate the result using a prespecified horizon.'
              : 'The synthetic protocol has no minimum practical effect. Compare the interval with a business threshold before making a decision.'}</p>
            {data.comparisons.some((row) => row.role === 'guardrail' && row.result === 'Significant positive effect') &&
              <p className="notice">At least one treatment increased the share of users with payment failures. Review this guardrail before any rollout.</p>}
            <p>{data.guardrail_available ? 'Payment failures are monitored as a guardrail.' : 'No guardrail is available for this experiment.'} Synthetic dataset.</p>
          </div>
        </ChartCard>
        <Section id="experiment-quality"><ChartCard title="Assignment quality" description="Allocation is tested on all valid assignments, irrespective of outcome maturity.">
          <div className="experiment-copy">
            <p><strong>{data.srm_flag ? 'Sample ratio mismatch' : data.srm_p == null ? 'SRM unavailable' : 'No SRM detected'}</strong>
              {' · '}{data.srm_method} · p {probability(data.srm_p)} · threshold 0.01</p>
            <p>{decimal(data.immature)} with incomplete follow-up · {decimal(data.historical_target_events)} with pre-assignment target history excluded · {decimal(data.overlap_participants)} also assigned to another experiment.</p>
            {data.warnings.length > 0 && <ul>{data.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>}
          </div>
          <DataTable label="Variant allocation" rows={data.variants} sortable columns={[
            { key: 'variant' }, { key: 'is_control' }, { key: 'assignments' }, { key: 'mature' },
            { key: 'expected_share' }, { key: 'observed_share' },
          ]}/>
        </ChartCard></Section>
        <div className="dashboard-charts experiment-pairs">
          <ChartCard title="Assigned participants by variant"><Chart label="Assigned participants by variant" interactive
            data={[{ type: 'bar', name: 'Assignments', x: data.variants.map((arm) => title(arm.variant)), y: data.variants.map((arm) => arm.assignments) }]}/></ChartCard>
          <ChartCard title="Primary metric by variant">{comparison?.control_value == null
            ? <EmptyState/> : <Chart label="Primary metric by variant" interactive layout={{ yaxis: { tickformat: '.0%' } }}
              data={[{ type: 'bar', name: data.primary_metric ?? 'Conversion', x: [comparison.control, ...primary.map((row) => row.treatment)],
                y: [comparison.control_value, ...primary.map((row) => row.treatment_value)], hovertemplate: '%{x}: %{y:.2%}<extra></extra>' }]}/>}</ChartCard>
        </div>
        <Section id="statistical-analysis"><StatisticalAnalysis rows={displayed} alpha={data.alpha}/></Section>
        <div className="dashboard-charts experiment-pairs">
          <ExperimentTrend label="Cumulative assignments" data={data} arms={relevantArms} field="assignments"/>
          <ExperimentTrend label="Cumulative mature conversion" data={data} arms={relevantArms} field="value"/>
        </div>
      </>
    }}</QueryState>
  </>
}

function StatisticalAnalysis({ rows, alpha }: { rows: Comparison[]; alpha: number }) {
  const rates = rows.filter((row) => row.unit === 'ratio' && row.effect != null && row.ci_low != null && row.ci_high != null)
  const multiArm = new Set(rates.map((row) => row.treatment)).size > 1
  const shortNames: Record<string, string> = {
    'Onboarding Completion': 'Onboarding', 'Activation Rate': 'Activation', 'First Payment Conversion': 'First payment',
    'Return on Last Observation Day': 'Return · last day', 'Users with Payment Failure': 'Payment failures',
  }
  const labels = rates.map((row) => (shortNames[row.metric] ?? row.metric) + (multiArm ? ' · ' + row.treatment : ''))
  return <ChartCard title="Statistical analysis" description={`${percent(1 - alpha)} per-comparison intervals. Holm-adjusted p-values govern significance within each metric family.`}>
    {rates.length > 0 && <Chart label="Binary effects and confidence intervals" interactive data={[{
      type: 'scatter', mode: 'markers', name: 'Effect', x: rates.map((row) => row.effect! * 100), y: labels,
      error_x: { type: 'data', symmetric: false, array: rates.map((row) => (row.ci_high! - row.effect!) * 100),
        arrayminus: rates.map((row) => (row.effect! - row.ci_low!) * 100) },
      customdata: rates.map((row) => [row.metric, interval(row)]),
      hovertemplate: '%{customdata[0]}<br>Effect: %{x:.2f} pp<br>%{customdata[1]}<extra></extra>',
    }]} layout={{ xaxis: { ticksuffix: ' pp', zeroline: true, nticks: 5 }, margin: { t: 22, r: 20, b: 46, l: 112 },
      height: Math.max(240, rates.length * 35 + 95), showlegend: false }}/>}
    <DataTable label="Statistical comparisons" rows={rows} sortable columns={[
      ...['metric', 'role', 'control', 'treatment', 'control_n', 'treatment_n', 'control_events', 'treatment_events'].map((key) => ({ key })),
      { key: 'control_value', render: (row) => metricValue(row.control_value, row.unit) },
      { key: 'treatment_value', render: (row) => metricValue(row.treatment_value, row.unit) },
      { key: 'effect', label: 'Absolute Effect', render: (row) => effect(row.effect, row.unit) },
      { key: 'uplift', label: 'Relative Uplift', render: (row) => row.uplift == null ? dash : percent(row.uplift) },
      { key: 'ci_low', label: 'Confidence Interval', render: interval },
      { key: 'p_value', label: 'Raw p-value', render: (row) => probability(row.p_value) },
      { key: 'adjusted_p', label: 'Adjusted p-value', render: (row) => probability(row.adjusted_p) },
      { key: 'method' }, { key: 'result' },
    ]}/>
  </ChartCard>
}

function ExperimentTrend({ label, data, arms, field }: { label: string; data: Experiment; arms: Experiment['variants']; field: 'assignments' | 'value' }) {
  const traces: Data[] = arms.map(({ variant }) => {
    const rows = data.trends.filter((row) => row.variant === variant)
    return { type: 'scatter', mode: 'lines', name: title(variant), x: rows.map((row) => row.day),
      y: rows.map((row) => row[field]), customdata: rows.map((row) => row.mature), connectgaps: false,
      hovertemplate: field === 'value' ? '%{x}<br>%{y:.2%}<br>Mature sample: %{customdata}<extra>%{fullData.name}</extra>'
        : '%{x}<br>%{y} assignments<extra>%{fullData.name}</extra>' }
  })
  return <ChartCard title={label} description="Grouped by UTC enrollment day. Mature outcomes use one fixed horizon.">
    {data.trends.length ? <Chart label={label} data={traces} interactive layout={{
      yaxis: field === 'value' ? { tickformat: '.0%' } : {},
    }}/> : <EmptyState/>}
  </ChartCard>
}

const sizeDefaults = { baseline: '0.10', mde: '0.02', mode: 'absolute', alpha: '0.05', power: '0.80', ratio: '1' }
const calculatorFields: Field[] = [
  { key: 'baseline', label: 'Baseline conversion rate', min: .0001, max: .9999, step: 'any' },
  { key: 'mde', label: 'Minimum detectable effect', min: .000001, max: 10, step: 'any' },
  { key: 'mode', label: 'MDE scale', choices: [['absolute', 'Absolute'], ['relative', 'Relative']] },
  { key: 'alpha', label: 'Significance level', min: .001, max: .25, step: 'any' },
  { key: 'power', label: 'Statistical power', min: .5, max: .999, step: 'any' },
  { key: 'ratio', label: 'Allocation ratio (treatment ÷ control)', min: .05, max: 20, step: 'any' },
  { key: 'daily', label: 'Estimated eligible participants per day', min: .01, step: 'any' },
]

export function SampleSizeCalculator() {
  const [search] = useSearchParams()
  const params = pick({ ...sizeDefaults, ...Object.fromEntries(search) }, calculatorFields.map((field) => field.key))
  const query = useReport('/api/v1/experiments/sample-size', params, search.has('calculate'))
  return <>
    <PageHeader title="Sample Size Calculator" description="Plan recruitment for a two-sided comparison of independent conversion rates."/>
    <Tabs/>
    <p className="dashboard-caption">Enter probabilities as decimals. An absolute MDE of 0.02 means two percentage points. A relative MDE of 0.02 means 2% of baseline.</p>
    <AnalysisForm fields={calculatorFields} initial={sizeDefaults} calculator/>
    {search.has('calculate') ? <QueryState query={query}>{(data) => <>
      <ChartCard title="Recruitment plan"><div className="experiment-copy"><p>Expected treatment conversion <strong>{percent(data.treatment)}</strong></p></div></ChartCard>
      <Cards metrics={[
        ['Required Control Sample Size', data.control, 'Participants required in control.'],
        ['Required Treatment Sample Size', data.treated, 'Participants required in treatment.'],
        ['Total Sample Size', data.total, 'Sum after upward rounding.'],
        ['Estimated Recruitment Duration (days)', data.recruitment_days, 'Requires a daily volume estimate. Add outcome follow-up after recruitment.'],
      ]}/>
    </>}</QueryState> : <EmptyState>Enter assumptions and calculate to see the required sample.</EmptyState>}
  </>
}
