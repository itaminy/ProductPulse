import { ChevronRight, Menu } from 'lucide-react'
import { Suspense, useEffect, useRef, useState } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import { Sidebar, navigation } from './Sidebar'
import { LoadingSkeleton } from '../ui/States'

export function AppLayout() {
  const [collapsed, setCollapsed] = useState(false)
  const [open, setOpen] = useState(false)
  const menu = useRef<HTMLButtonElement>(null)
  const { pathname } = useLocation()
  const navPath = pathname === '/mrr' ? '/revenue' : pathname.startsWith('/experiments/') ? '/experiments' : pathname
  const group = navigation.find(({ items }) => items.some(([path]) => path === navPath))
  const name = group?.items.find(([path]) => path === navPath)?.[1] ?? 'Page'
  useEffect(() => {
    if (!open) return
    const drawer = document.getElementById('app-navigation')
    drawer?.querySelector<HTMLButtonElement>('.mobile-close')?.focus()
    const close = (event: KeyboardEvent) => {
      if (event.key === 'Escape') { setOpen(false); menu.current?.focus() }
      if (event.key !== 'Tab' || !drawer) return
      const controls = Array.from(drawer.querySelectorAll<HTMLElement>('button, a[href]'))
        .filter((element) => element.getClientRects().length)
      const first = controls[0]
      const last = controls.at(-1)
      if (event.shiftKey && document.activeElement === first && last) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last && first) {
        event.preventDefault()
        first.focus()
      }
    }
    window.addEventListener('keydown', close)
    return () => window.removeEventListener('keydown', close)
  }, [open])
  return <div className={`app-shell ${collapsed ? 'collapsed' : ''}`}>
    <a className="skip-link" href="#main-content">Skip to content</a>
    {open && <button className="mobile-backdrop" aria-label="Dismiss navigation" onClick={() => setOpen(false)}/>}
    <Sidebar collapsed={collapsed} open={open} collapse={() => setCollapsed(!collapsed)} close={() => setOpen(false)}/>
    <div className="workspace">
      <header className="topbar"><div className="breadcrumb">
        <button ref={menu} className="icon-button mobile-menu" aria-label="Open navigation"
          aria-expanded={open} aria-controls="app-navigation" onClick={() => setOpen(!open)}><Menu size={22}/></button>
        {group && <><span>{group.title}</span><ChevronRight size={14}/></>}<strong>{name}</strong>
      </div><div className="workspace-context"><span/> Demo workspace</div></header>
      <main id="main-content" tabIndex={-1} className="main-content"><Suspense fallback={<LoadingSkeleton/>}><Outlet/></Suspense></main>
    </div>
  </div>
}
