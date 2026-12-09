import { lazy, Suspense } from 'react'
import type { Data, Layout } from 'plotly.js'
import { LoadingSkeleton } from '../ui/States'

const LazyPlot = lazy(() => import('./Plot'))

export function Chart(props: { data: Data[]; layout?: Partial<Layout>; label: string; interactive?: boolean }) {
  return <Suspense fallback={<LoadingSkeleton/>}><LazyPlot {...props}/></Suspense>
}
