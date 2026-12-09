import type { ReactNode } from 'react'
import { useState } from 'react'
import { decimal, decimalPattern, fixedDecimal, money, percent, timestamp, title } from '../../utils/format'
import { EmptyState } from './States'

const moneyFields = /(^|_)(mrr|arr|cash|monetary|spend|cost_per_registration|arpu|arppu|observed_ltv|cac)$/
const ratioFields = /rate|conversion|retention($|_d)|share|dau_mau|wau_mau|^(activation_d7|grr|nrr)$/

function renderValue(value: unknown, key: string, currency: string): ReactNode {
  if (value == null) return <span className="muted" aria-label="Not available">—</span>
  if (typeof value === 'boolean') return value ? 'Yes' : 'No'
  if (typeof value === 'number' || (typeof value === 'string' && decimalPattern.test(value))) {
    if (key === 'ltv_cac') return decimal(value as number, 2, 2) + '×'
    if (moneyFields.test(key) || key === 'refunds') return money(value as number, currency, true)
    if (ratioFields.test(key)) return percent(value as number)
    if (key.endsWith('_seconds')) return decimal(value as number, 0, 2)
    return decimal(value as number)
  }
  if (typeof value === 'string' && /^\d{4}-\d{2}-\d{2}T/.test(value)) return timestamp(value)
  if (key === 'status') return <span className={`status-chip ${value === 'succeeded' ? 'success' : value === 'failed' ? 'failure' : ''}`}>{title(String(value))}</span>
  if (typeof value === 'object') return JSON.stringify(value)
  return String(value)
}

const numeric = /^-?\d+(\.\d+)?$/

function compare(left: unknown, right: unknown, descending: boolean) {
  if (left == null) return right == null ? 0 : 1
  if (right == null) return -1
  const a = fixedDecimal(String(left))
  const b = fixedDecimal(String(right))
  const result = numeric.test(a) && numeric.test(b)
    ? compareNumeric(a, b)
    : a.localeCompare(b, 'en', { numeric: true })
  return descending ? -result : result
}

function compareNumeric(a: string, b: string) {
  const [wholeA, fractionA = ''] = a.replace(/^-/, '').split('.')
  const [wholeB, fractionB = ''] = b.replace(/^-/, '').split('.')
  const precision = Math.max(fractionA.length, fractionB.length)
  const exactA = BigInt((a.startsWith('-') ? '-' : '') + wholeA + fractionA.padEnd(precision, '0'))
  const exactB = BigInt((b.startsWith('-') ? '-' : '') + wholeB + fractionB.padEnd(precision, '0'))
  return exactA === exactB ? 0 : exactA < exactB ? -1 : 1
}

export function DataTable<T extends object>({ rows, currency = 'USD', columns, label = 'Report data', sortable = false }: {
  rows: readonly T[]; currency?: string | null; columns?: Array<{ key: string; label?: string; render?: (row: T) => ReactNode }>
  label?: string; sortable?: boolean
}) {
  const [sort, setSort] = useState<{ key: string; descending: boolean }>()
  if (rows.length === 0) return <EmptyState/>
  const fields = columns ?? Object.keys(rows[0]).map((key) => ({ key, label: title(key), render: undefined }))
  const records = rows as readonly Record<string, unknown>[]
  const ordered = sort && fields.some(({ key }) => key === sort.key)
    ? [...records].sort((a, b) => compare(a[sort.key], b[sort.key], sort.descending))
    : records
  return <div className="table-scroll" tabIndex={0} role="region" aria-label={label}><table>
    <thead><tr>{fields.map(({ key, label }) => <th scope="col" key={key}
      aria-sort={sort?.key === key ? sort.descending ? 'descending' : 'ascending' : undefined}>
      {sortable ? <button type="button" className="text-button sort-header"
        onClick={() => setSort({ key, descending: sort?.key === key && !sort.descending })}>
        {label ?? title(key)} <span aria-hidden="true">{sort?.key === key ? sort.descending ? '↓' : '↑' : '↕'}</span>
      </button> : (label ?? title(key))}
    </th>)}</tr></thead>
    <tbody>{ordered.map((row, index) => {
      return <tr key={index}>{fields.map(({ key, render }) => <td key={key}>{render ? render(row as T) : renderValue(row[key], key, currency ?? 'USD')}</td>)}</tr>
    })}</tbody>
  </table></div>
}
