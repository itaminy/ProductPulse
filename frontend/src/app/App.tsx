import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { lazy, useEffect, useState } from 'react'
import { BrowserRouter, Link, Route, Routes, useLocation } from 'react-router-dom'
import { AppLayout } from '../components/layout/AppLayout'
import { PageHeader } from '../components/layout/PageHeader'
import { QueryState } from '../components/ui/States'
import { ThemeContext, type Theme } from '../hooks/theme'
import { useReport } from '../hooks/useReport'
const DataQuality = lazy(() => import('../pages/Monitoring').then(({ DataQuality: View }) => ({ default: View })))
const EtlHistory = lazy(() => import('../pages/Monitoring').then(({ EtlHistory: View }) => ({ default: View })))
const RevenueDashboard = lazy(() => import('../pages/FinanceDashboards').then(({ RevenueDashboard: View }) => ({ default: View })))
const RfmDashboard = lazy(() => import('../pages/FinanceDashboards').then(({ RfmDashboard: View }) => ({ default: View })))
const ExperimentDetail = lazy(() => import('../pages/Experiments').then(({ ExperimentDetail: View }) => ({ default: View })))
const ExperimentOverview = lazy(() => import('../pages/Experiments').then(({ ExperimentOverview: View }) => ({ default: View })))
const SampleSizeCalculator = lazy(() => import('../pages/Experiments').then(({ SampleSizeCalculator: View }) => ({ default: View })))
const Overview = lazy(() => import('../pages/Overview').then(({ Overview: View }) => ({ default: View })))

function productRoute(key: keyof typeof import('../pages/ProductDashboards')) {
  return lazy(() => import('../pages/ProductDashboards').then((module) => ({ default: module[key] })))
}

const dashboards = {
  activity: productRoute('ActivityDashboard'), funnels: productRoute('FunnelsDashboard'),
  cohorts: productRoute('CohortsDashboard'), retention: productRoute('RetentionDashboard'),
  churn: productRoute('ChurnDashboard'), segments: productRoute('SegmentsDashboard'),
  acquisition: productRoute('AcquisitionDashboard'),
}

export function AppRoutes() {
  const { pathname } = useLocation()
  const page = pathname.replace(/^\/|\/$/g, '')
  const requiresOptions = page === '' || ['revenue', 'mrr', 'rfm'].includes(page) || Object.hasOwn(dashboards, page)
  const options = useReport('/api/v1/filters', {}, requiresOptions)
  return <Routes><Route element={<AppLayout/>}>
    <Route index element={<QueryState query={options}>{(data) => <Overview options={data}/>}</QueryState>}/>
    {Object.entries(dashboards).map(([name, Dashboard]) => <Route key={name} path={name}
      element={<QueryState query={options}>{(data) => <Dashboard options={data}/>}</QueryState>}/>)}
    <Route path="revenue" element={<QueryState query={options}>{(data) => <RevenueDashboard options={data}/>}</QueryState>}/>
    <Route path="mrr" element={<QueryState query={options}>{(data) => <RevenueDashboard options={data} movement/>}</QueryState>}/>
    <Route path="rfm" element={<QueryState query={options}>{(data) => <RfmDashboard options={data}/>}</QueryState>}/>
    <Route path="data-quality" element={<DataQuality/>}/>
    <Route path="etl-history" element={<EtlHistory/>}/>
    <Route path="experiments" element={<ExperimentOverview/>}/>
    <Route path="experiments/sample-size" element={<SampleSizeCalculator/>}/>
    <Route path="experiments/:code" element={<ExperimentDetail/>}/>
    <Route path="*" element={<><PageHeader title="Page not found" description="Choose a report from the main navigation."/>
      <Link to="/" className="button secondary">Back to Overview</Link></>}/>
  </Route></Routes>
}

export function App() {
  const [queryClient] = useState(() => new QueryClient({ defaultOptions: { queries: { refetchOnWindowFocus: false } } }))
  const [theme, setTheme] = useState<Theme>(() => localStorage.getItem('productpulse-theme') === 'dark' ? 'dark' : 'light')
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('productpulse-theme', theme)
  }, [theme])
  return <ThemeContext.Provider value={{ theme, toggle: () => setTheme(theme === 'dark' ? 'light' : 'dark') }}>
    <QueryClientProvider client={queryClient}><BrowserRouter><AppRoutes/></BrowserRouter></QueryClientProvider>
  </ThemeContext.Provider>
}
