import type { paths } from '../types/openapi'

export type ApiPath = keyof paths
export type ApiData<P extends ApiPath> = paths[P]['get'] extends {
  responses: { 200: { content: { 'application/json': infer Data } } }
} ? Data : never
export type Params = Record<string, string | number | undefined>
const base = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

export class ApiError extends Error {
  constructor(message: string, readonly kind: 'offline' | 'timeout' | 'server', readonly status?: number) {
    super(message)
  }
}

async function request(path: ApiPath, params: Params, signal?: AbortSignal) {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') query.set(key, String(value))
  }
  const timeout = AbortSignal.timeout(30_000)
  try {
    const response = await fetch(`${base}${path}${query.size ? '?' + query : ''}`, {
      signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
    })
    if (!response.ok) {
      const error = await response.json().catch(() => null) as { message?: string } | null
      throw new ApiError(error?.message ?? 'The API could not return this report.',
        response.status === 504 ? 'timeout' : response.status === 502 || response.status === 503 ? 'offline' : 'server',
        response.status)
    }
    return response
  } catch (error) {
    if (signal?.aborted || error instanceof ApiError) throw error
    if (timeout.aborted) throw new ApiError('The report took too long to load.', 'timeout')
    throw new ApiError('ProductPulse could not reach the API.', 'offline')
  }
}

export async function apiGet<P extends ApiPath>(path: P, params: Params = {}, signal?: AbortSignal): Promise<ApiData<P>> {
  return (await request(path, params, signal)).json() as Promise<ApiData<P>>
}

export async function downloadReport(report: string, format: 'csv' | 'json', params: Params) {
  const response = await request('/api/v1/export', { ...params, report, format })
  await saveDownload(response, `productpulse-${report}.${format}`)
}

export async function downloadExperiment(code: string, format: 'csv' | 'json', params: Params) {
  const response = await request(`/api/v1/experiments/${encodeURIComponent(code)}/export` as '/api/v1/experiments/{code}/export',
    { ...params, format })
  await saveDownload(response, `productpulse-experiment.${format}`)
}

async function saveDownload(response: Response, expected: string) {
  const name = response.headers.get('Content-Disposition')?.match(/filename="([a-z0-9-]+\.(csv|json))"/i)?.[1]
  if (name !== expected) {
    throw new ApiError('The API returned an unexpected download filename.', 'server')
  }
  const blob = await response.blob()
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = name
  document.body.append(anchor)
  anchor.click()
  anchor.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
