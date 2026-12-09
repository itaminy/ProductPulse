import { Download } from 'lucide-react'
import { useState } from 'react'
import { downloadExperiment, downloadReport, type Params } from '../../api/client'

export function ExportButton({ report, params, page = false, experiment }: {
  report: string; params: Params; page?: boolean; experiment?: string
}) {
  const [format, setFormat] = useState<'csv' | 'json'>('csv')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  async function handleExport() {
    setBusy(true)
    setMessage('')
    try {
      if (experiment) await downloadExperiment(experiment, format, params)
      else await downloadReport(report, format, params)
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Download failed.')
    } finally {
      setBusy(false)
    }
  }
  return <div className="export-control">
    <select aria-label="Export format" className="export-format" value={format}
      onChange={(event) => setFormat(event.target.value as 'csv' | 'json')}>
      <option value="csv">CSV</option><option value="json">JSON</option>
    </select>
    <button className="button secondary" disabled={busy} onClick={handleExport}><Download size={16}/>
      {busy ? 'Downloading…' : page ? 'Export page' : 'Export'}</button>
    {message && <p role="alert" className="export-error">{message}</p>}
  </div>
}
