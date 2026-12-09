import { ArrowDownRight, ArrowUpRight, Info, Minus } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import { decimal, money, percent } from '../../utils/format'

export function MetricTooltip({ description }: { description: string }) {
  return <details className="metric-tooltip"><summary aria-label="Metric definition"><Info size={14}/></summary>
    <span>{description}</span></details>
}

export function MetricCard({ label, value, kind = 'number', currency = 'USD', change, description, icon: Icon, accent }: {
  label: string; value: string | number | null; kind?: 'number' | 'money' | 'percent'; currency?: string
  change?: string | null; description: string; icon: LucideIcon; accent?: 'blue' | 'wine'
}) {
  const amount = value === null ? '—' : kind === 'money' ? money(value, currency) :
    kind === 'percent' ? percent(value) : decimal(value)
  const direction = change === null || change === undefined ? null : Number(change)
  const Trend = direction === null || direction === 0 ? Minus : direction > 0 ? ArrowUpRight : ArrowDownRight
  return <article className="metric-card" aria-label={label}>
    <div className="metric-top">
      <span className={`metric-icon ${accent === 'blue' ? 'blue' : ''}`}><Icon size={17}/></span>
      <MetricTooltip description={description}/>
    </div>
    <div className="metric-label">{label}</div>
    <div className="metric-number" data-compact={kind === 'money' && amount.length >= 13 || undefined}
      title={value === null ? 'Not available' : undefined}>{amount}</div>
    {direction !== null && <div className={`metric-change ${direction > 0 ? 'positive' : direction < 0 ? 'negative' : ''}`}>
      <Trend size={14}/><span>{direction > 0 ? '+' : ''}{percent(change!)}</span><span className="muted">vs previous</span>
    </div>}
  </article>
}

export function ChartCard({ title, description, children }: { title: string; description?: string; children: ReactNode }) {
  return <section className="chart-card"><div className="panel-heading"><h3>{title}</h3>
    {description && <p>{description}</p>}</div>{children}</section>
}
