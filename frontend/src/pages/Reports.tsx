import { Link, useSearchParams } from 'react-router-dom'
import { PageHeader } from '../components/layout/PageHeader'
import { ChartCard } from '../components/ui/Cards'
import { DataTable } from '../components/ui/DataTable'
import { ExportButton } from '../components/ui/ExportButton'
import { Pagination } from '../components/ui/Pagination'
import { EmptyState, QueryState } from '../components/ui/States'
import { FilterBar } from '../features/filters/FilterBar'
import { common, pick, readFilters, snapshot, type Options } from '../features/filters/model'
import { useReport } from '../hooks/useReport'
const pages = {
  revenue: { label: 'Revenue', description: 'Inspect cash movements, refunds, and paid customer metrics.', fields: [...common, 'currency'] },
  mrr: { label: 'Recurring Revenue', description: 'Review opening, closing, and net changes in recurring revenue by period.',
    fields: [...common, 'currency', 'grain'] },
  rfm: { label: 'RFM Analysis', description: 'Inspect recency, purchase frequency, and monetary value at the selected snapshot.',
    fields: [...snapshot, 'currency'], paged: true },
}
export type ReportKey = keyof typeof pages

export function ReportPage({ name, options }: { name: ReportKey; options: Options }) {
  const [search] = useSearchParams()
  const page = pages[name]
  const values = readFilters(search, options)
  const params = pick(values, page.fields)
  if ('paged' in page && values.offset) params.offset = values.offset
  if ('paged' in page && values.limit) params.limit = values.limit
  const ready = Boolean(values.end_date && (!(page.fields as readonly string[]).includes('start_date') || values.start_date))
  const query = useReport(`/api/v1/${name}`, params, ready)
  return <>
    <PageHeader title={page.label} description={page.description}>{ready && <ExportButton report={name} params={params}/>}</PageHeader>
    {(name === 'revenue' || name === 'mrr') && <div className="subtabs">
      <Link to={{ pathname: '/revenue', search: search.toString() }} aria-current={name === 'revenue' ? 'page' : undefined}>Cash flow</Link>
      <Link to={{ pathname: '/mrr', search: search.toString() }} aria-current={name === 'mrr' ? 'page' : undefined}>MRR & ARR</Link>
    </div>}
    <FilterBar values={values} options={options} fields={page.fields}/>
    <ChartCard title="Report data">
      {!ready ? <EmptyState>Select a reporting period to view data.</EmptyState> : <QueryState query={query}>{(response) => {
        const rows = Array.isArray(response.data) ? response.data : [response.data]
        return <>
          {Boolean(response.warnings?.length) && <p className="notice">{response.warnings?.join(' ')}</p>}
          <DataTable<object> label={page.label} rows={rows} currency={response.currency}/>
          {response.pagination && <Pagination info={response.pagination} count={rows.length}/>}
        </>
      }}</QueryState>}
    </ChartCard>
  </>
}
