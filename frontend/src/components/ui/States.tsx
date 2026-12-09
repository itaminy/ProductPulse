import { AlertCircle, Inbox, RefreshCw } from 'lucide-react'
import type { ReactNode } from 'react'
import { ApiError } from '../../api/client'

export function LoadingSkeleton() {
  return <div className="skeleton" role="status" aria-label="Loading report"><span/><span/><span/></div>
}

export function EmptyState({ children = 'No records match these filters.' }: { children?: ReactNode }) {
  return <div className="report-state"><Inbox size={22}/><p>{children}</p></div>
}

export function ErrorState({ error, retry }: { error: unknown; retry: () => void }) {
  const labels = { offline: 'API unavailable', timeout: 'Request timed out', server: 'Report unavailable' }
  return <div className="report-state" role="alert"><AlertCircle size={22}/>
    <strong>{error instanceof ApiError ? labels[error.kind] : 'Report unavailable'}</strong>
    {error instanceof ApiError && <p>{error.message}</p>}
    <button className="button secondary" onClick={retry}><RefreshCw size={14}/> Retry</button>
  </div>
}

export function QueryState<T>({ query, children }: {
  query: { data: T | undefined; error: unknown; isPending: boolean; isError: boolean; refetch: () => unknown }
  children: (data: T) => ReactNode
}) {
  if (query.isPending) return <LoadingSkeleton/>
  if (query.isError) return <ErrorState error={query.error} retry={query.refetch}/>
  return query.data === undefined ? <EmptyState/> : children(query.data)
}
