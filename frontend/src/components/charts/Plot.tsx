import { useEffect, useRef, useState } from 'react'
import createPlot from 'react-plotly.js/factory'
import Plotly from 'plotly.js-basic-dist-min'
import type { Data, Layout } from 'plotly.js'
import { useTheme } from '../../hooks/theme'

const Plot = createPlot(Plotly)
const colors = ['#0677A1', '#895061', '#78244C', '#2D4159', '#59253A', '#468e9e']
const darkColors = ['#62bfdf', '#d38d9f', '#da81ac', '#a3b6e4', '#b37897', '#72b6a5']
const config = { displayModeBar: false, responsive: true, displaylogo: false }

export default function Chart({ data, layout = {}, label, interactive = false }: {
  data: Data[]; layout?: Partial<Layout>; label: string; interactive?: boolean
}) {
  const host = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  const { theme } = useTheme()
  useEffect(() => {
    const node = host.current
    if (!node) return
    const observer = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)))
    observer.observe(node)
    return () => observer.disconnect()
  }, [])
  const dark = theme === 'dark'
  const grid = dark ? '#53627a' : '#ebe6eb'
  const ink = dark ? '#e2e5ed' : '#615968'
  return <div className="plot-host" ref={host} role={interactive ? 'region' : 'img'} aria-label={label}>
    {width > 0 && <Plot data={data} config={{
      ...config, displayModeBar: interactive, modeBarButtonsToRemove: ['select2d', 'lasso2d'],
      toImageButtonOptions: { format: 'png', filename: 'productpulse-' + label.toLowerCase().replace(/[^a-z0-9]+/g, '-') },
    }}
      layout={{
        width, height: 268, paper_bgcolor: interactive ? (dark ? '#2D4159' : '#ffffff') : 'transparent',
        plot_bgcolor: 'transparent',
        font: { family: 'Inter Variable, sans-serif', color: ink, size: 11 },
        colorway: dark ? darkColors : colors, margin: { t: 12, r: 14, b: 70, l: 53 }, showlegend: true,
        legend: { orientation: 'h', x: 0, y: -0.24, font: { size: 10 } },
        ...(interactive ? { modebar: { bgcolor: 'transparent', color: ink, activecolor: dark ? '#62bfdf' : '#0677A1' } } : {}),
        ...layout,
        xaxis: { showgrid: false, automargin: true, tickfont: { color: ink }, ...layout.xaxis },
        yaxis: { gridcolor: grid, zerolinecolor: grid, automargin: true, tickfont: { color: ink }, ...layout.yaxis },
      }}/>}
  </div>
}
