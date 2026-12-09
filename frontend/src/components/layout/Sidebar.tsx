import {
  Activity, ChartNoAxesCombined, CircleDollarSign, Database, FlaskConical, Funnel,
  Gauge, History, LayoutGrid, Moon, PanelLeftClose, PanelLeftOpen, ScanLine,
  ShieldCheck, Sun, Target, TrendingDown, UsersRound, X,
} from 'lucide-react'
import { NavLink, useLocation } from 'react-router-dom'
import { useTheme } from '../../hooks/theme'

export const navigation = [
  { title: 'Product analytics', items: [
    ['/', 'Overview', LayoutGrid], ['/activity', 'User Activity', Activity], ['/funnels', 'Conversion Funnels', Funnel],
    ['/cohorts', 'Cohort Analysis', UsersRound], ['/retention', 'Retention', Gauge],
    ['/churn', 'Churn', TrendingDown], ['/segments', 'User Segments', ScanLine],
  ] },
  { title: 'Business analytics', items: [
    ['/revenue', 'Revenue', CircleDollarSign], ['/acquisition', 'Acquisition', Target], ['/rfm', 'RFM Analysis', ChartNoAxesCombined],
  ] },
  { title: 'Experiments', items: [['/experiments', 'A/B Testing', FlaskConical]] },
  { title: 'Data management', items: [['/data-quality', 'Data Quality', ShieldCheck], ['/etl-history', 'ETL History', History]] },
] as const

export function ThemeSwitcher() {
  const { theme, toggle } = useTheme()
  const Icon = theme === 'dark' ? Sun : Moon
  const label = theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'
  return <button className="theme-toggle" title={label} aria-label={label} onClick={toggle}>
    <Icon size={17}/><span>{theme === 'dark' ? 'Light mode' : 'Dark mode'}</span>
  </button>
}

export function Sidebar({ collapsed, open, collapse, close }: {
  collapsed: boolean; open: boolean; collapse: () => void; close: () => void
}) {
  const { pathname, search } = useLocation()
  return <aside className={`sidebar ${open ? 'mobile-open' : ''}`} id="app-navigation">
    <div className="sidebar-brand">
      <NavLink to={{ pathname: '/', search }} onClick={close} className="brand-link" aria-label="ProductPulse Overview">
        <span className="brand-icon"><Activity size={23} strokeWidth={2.3}/></span>
        <span className="brand-name">Product<span>Pulse</span></span>
      </NavLink>
      <button className="icon-button sidebar-collapse" onClick={collapse}
        aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}>
        {collapsed ? <PanelLeftOpen size={17}/> : <PanelLeftClose size={17}/>}
      </button>
      <button className="icon-button mobile-close" onClick={close} aria-label="Close navigation"><X size={18}/></button>
    </div>
    <nav aria-label="Main navigation" className="sidebar-nav">{navigation.map((group) => <section key={group.title} aria-label={group.title}>
      <h2>{group.title}</h2>
      {group.items.map(([path, text, Icon]) => <NavLink to={{ pathname: path, search }} end={path === '/'} key={path}
        title={text} aria-label={text} onClick={close}
        className={({ isActive }) => 'nav-link' + (isActive || (pathname === '/mrr' && path === '/revenue') ? ' active' : '')}>
        <Icon size={17}/><span>{text}</span>
      </NavLink>)}
    </section>)}</nav>
    <div className="sidebar-footer">
      <ThemeSwitcher/>
      <div className="demo-label" title="Synthetic demo dataset"><Database size={17}/>
        <div><strong>Demo dataset</strong><small>Synthetic product data</small></div></div>
    </div>
  </aside>
}
