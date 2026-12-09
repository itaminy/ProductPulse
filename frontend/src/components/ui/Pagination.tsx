import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'

export function Pagination({ info, count }: { info: { limit: number; offset: number; has_more: boolean }; count: number }) {
  const [search, setSearch] = useSearchParams()
  function move(offset: number) {
    const next = new URLSearchParams(search)
    if (offset > 0) next.set('offset', String(offset))
    else next.delete('offset')
    setSearch(next)
  }
  return <nav className="pagination" aria-label="Results pagination">
    <span>{count > 0 ? `Rows ${info.offset + 1}–${info.offset + count}` : 'No rows on this page'}</span>
    <div><button className="button secondary" disabled={!info.offset} onClick={() => move(Math.max(0, info.offset - info.limit))}>
      <ChevronLeft size={14}/> Previous</button>
    <button className="button secondary" disabled={!info.has_more} onClick={() => move(info.offset + info.limit)}>
      Next <ChevronRight size={14}/></button></div>
  </nav>
}
