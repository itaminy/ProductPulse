import type { ApiData, Params } from '../../api/client'

export type Options = ApiData<'/api/v1/filters'>
export const common = ['start_date', 'end_date', 'as_of_date', 'country', 'acquisition_channel'] as const
export const snapshot = ['end_date', 'as_of_date', 'country', 'acquisition_channel'] as const
export type FilterValues = Record<string, string>

export function readFilters(search: URLSearchParams, options: Options): FilterValues {
  return {
    start_date: options.observed_from ?? '', end_date: options.observed_through ?? '',
    currency: options.currencies.includes('USD') ? 'USD' : (options.currencies[0] ?? 'USD'),
    grain: 'month', ...Object.fromEntries(search),
  }
}

export function pick(values: FilterValues, keys: readonly string[]): Params {
  return Object.fromEntries(keys.filter((key) => values[key]).map((key) => [key, values[key]]))
}
