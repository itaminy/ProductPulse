const group = (value: string) => value.replace(/\B(?=(\d{3})+(?!\d))/g, ',')
export const decimalPattern = /^-?\d+(?:\.\d+)?(?:e[+-]?\d+)?$/i

export function fixedDecimal(value: string | number) {
  const text = String(value)
  const match = /^(-?)(\d+)(?:\.(\d+))?e([+-]?\d+)$/i.exec(text)
  if (!match) return text
  const [, sign, integer, fraction = '', exponent] = match
  const raw = integer + fraction
  const digits = raw.replace(/^0+/, '')
  const point = integer.length + Number(exponent) - (raw.length - digits.length)
  if (!Number.isSafeInteger(point) || Math.abs(point) > 10_000) return text
  if (!digits) return '0'
  if (point <= 0) return sign + '0.' + '0'.repeat(-point) + digits
  if (point >= digits.length) return sign + digits.padEnd(point, '0')
  return sign + digits.slice(0, point) + '.' + digits.slice(point)
}

export function decimal(value: string | number, minimum = 0, maximum?: number) {
  const text = fixedDecimal(value)
  const match = /^(-?)(\d+)(?:\.(\d+))?$/.exec(text)
  if (!match) return text
  const [, sign, integer, fraction = ''] = match
  if (maximum === undefined) {
    const rest = fraction.replace(/0+$/, '').padEnd(minimum, '0')
    return sign + group(integer) + (rest ? '.' + rest : '')
  }
  const digits = fraction.slice(0, maximum).padEnd(maximum, '0')
  const rounded = BigInt(integer + digits) + (Number(fraction[maximum] ?? '0') >= 5 ? 1n : 0n)
  const full = rounded.toString().padStart(maximum + 1, '0')
  const whole = maximum ? full.slice(0, -maximum) : full
  const rest = (maximum ? full.slice(-maximum) : '').replace(/0+$/, '').padEnd(minimum, '0')
  return sign + group(whole) + (rest ? '.' + rest : '')
}

export function money(value: string | number, currency: string, exact = false) {
  const amount = decimal(value, 2, exact ? undefined : 2)
  return currency === 'USD' ? (amount.startsWith('-') ? '-$' + amount.slice(1) : '$' + amount) : `${currency} ${amount}`
}

export function percent(value: string | number) {
  const n = Number(value)
  return Number.isFinite(n) ? new Intl.NumberFormat('en-US', {
    style: 'percent', maximumFractionDigits: 2,
  }).format(n) : '—'
}

export function timestamp(value: string | null) {
  return value ? new Intl.DateTimeFormat('en-US', {
    dateStyle: 'medium', timeStyle: 'short', timeZone: 'UTC',
  }).format(new Date(value)) : '—'
}

export function title(value: string) {
  const words = value.replaceAll('_', ' ').replaceAll('-', ' ')
  return words.replace(/\b\w/g, (character) => character.toUpperCase())
}
