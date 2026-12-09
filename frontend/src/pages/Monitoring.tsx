import { CircleCheck, ClipboardList, FileWarning, ShieldCheck } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'
import { PageHeader } from '../components/layout/PageHeader'
import { ChartCard, MetricCard } from '../components/ui/Cards'
import { DataTable } from '../components/ui/DataTable'
import { Pagination } from '../components/ui/Pagination'
import { EmptyState, QueryState } from '../components/ui/States'
import { SelectFilter } from '../features/filters/FilterBar'
import { useReport } from '../hooks/useReport'
import { decimal, timestamp, title } from '../utils/format'

const states = ['running', 'succeeded', 'failed', 'interrupted', 'replayed'].map((value) => ({ value, label: title(value) }))

export function DataQuality() {
  const [search] = useSearchParams()
  const query = useReport('/api/v1/data-quality', {
    run_id: search.get('run_id') ?? undefined, limit: 10, offset: search.get('offset') ?? undefined,
  })
  return <>
    <PageHeader title="Data Quality" description="Monitor validation outcomes, quarantined records, and late data."/>
    <QueryState query={query}>{({ data, last_successful_at, pagination }) => data ? <>
      <div className="monitor-banner"><span className="badge-icon"><ShieldCheck size={20}/></span>
        <div><strong>Validation summary</strong><p>Run #{data.run.id} · Last successful import {timestamp(last_successful_at)} UTC</p></div>
        <span className={`status-chip ${data.run.status === 'succeeded' ? 'success' : ''}`}>{title(data.run.status)}</span>
      </div>
      <div className="metrics monitoring-metrics">
        <MetricCard label="Processed Records" value={data.run.read_count} icon={ClipboardList} description="Rows read by this ETL run."/>
        <MetricCard label="Accepted Records" value={data.run.accepted} icon={CircleCheck} description="Rows accepted before loading." accent="blue"/>
        <MetricCard label="Rejected Records" value={data.run.rejected} icon={FileWarning} description="Rows sent to quarantine."/>
        <MetricCard label="Error Rate" kind="percent" icon={ShieldCheck} description="Rejected rows divided by processed rows."
          value={data.run.read_count ? data.run.rejected / data.run.read_count : null} accent="blue"/>
      </div>
      <div className="chart-grid equal-charts">
        <ChartCard title="Validation results" description="Rule codes returned by ETL, including skipped records">
          {Object.keys(data.errors_by_code).length ? <DataTable rows={
            Object.entries(data.errors_by_code).map(([code, records]) => ({ code, records }))}/> :
            <EmptyState>No validation codes reported for this run.</EmptyState>}
        </ChartCard>
        <ChartCard title="Quarantine" description="Rejected record counts grouped by rule">
          {data.quarantine.length ? <DataTable rows={data.quarantine}/> : <EmptyState>No quarantined records in this run.</EmptyState>}
        </ChartCard>
      </div>
      <ChartCard title="Late data periods" description="Reporting periods affected by late, valid events">
        {data.affected_periods.length ? <DataTable rows={data.affected_periods}/> : <EmptyState>No affected periods for this page.</EmptyState>}
        {(pagination.has_more || pagination.offset > 0) && <Pagination info={pagination} count={data.affected_periods.length}/>}
      </ChartCard>
      <ChartCard title="Validation by table"><DataTable label="Validation by table" rows={data.tables}
        columns={['table_name', 'read_count', 'accepted', 'rejected', 'skipped', 'loaded'].map((key) => ({ key }))}/></ChartCard>
    </> : <EmptyState>No successful imports have been recorded.</EmptyState>}</QueryState>
  </>
}

export function EtlHistory() {
  const [search, setSearch] = useSearchParams()
  const status = search.get('status') ?? ''
  const query = useReport('/api/v1/etl/runs', { status, limit: 15, offset: search.get('offset') ?? undefined })
  function update(value: string) {
    const next = new URLSearchParams(search)
    if (value) next.set('status', value)
    else next.delete('status')
    next.delete('offset')
    setSearch(next)
  }
  return <>
    <PageHeader title="ETL History" description="Review import health, run durations, and loading outcomes."/>
    <div className="filter-bar single-filter"><SelectFilter label="Run status" value={status} all="All statuses" options={states} onChange={update}/></div>
    <QueryState query={query}>{({ data, pagination, last_successful_at }) =>
      <ChartCard title="Import runs" description={last_successful_at ? `Last successful import ${timestamp(last_successful_at)} UTC` : 'No successful imports yet'}>
        <DataTable label="Import runs" rows={data.map((row) => ({
          id: row.id, status: row.status, started_at: row.started_at, finished_at: row.finished_at,
          duration: row.timings_seconds.total != null ? `${decimal(row.timings_seconds.total, 1, 1)} s` :
            row.finished_at ? `${decimal((Date.parse(row.finished_at) - Date.parse(row.started_at)) / 1000, 1, 1)} s` : null,
          read_count: row.read_count, accepted: row.accepted, rejected: row.rejected, skipped: row.skipped, loaded: row.loaded,
        }))}/>
        <Pagination info={pagination} count={data.length}/>
      </ChartCard>
    }</QueryState>
  </>
}
