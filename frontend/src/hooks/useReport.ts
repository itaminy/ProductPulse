import { useQuery } from '@tanstack/react-query'
import { apiGet, type ApiPath, type Params } from '../api/client'

export function useReport<P extends ApiPath>(path: P, params: Params = {}, enabled = true) {
  return useQuery({
    queryKey: [path, params],
    queryFn: ({ signal }) => apiGet(path, params, signal),
    enabled,
    staleTime: path === '/api/v1/filters' ? 60_000 : 15_000,
    retry: false,
  })
}
