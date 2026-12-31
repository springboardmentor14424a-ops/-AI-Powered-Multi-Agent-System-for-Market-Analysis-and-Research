import { useEffect, useState } from 'react'
import api, { getErrorMessage } from '../api'

const REPORT_SECTIONS = [
  { key: 'overview', label: 'Company Overview' },
  { key: 'summary', label: 'Executive Summary' },
  { key: 'fundamental', label: 'Fundamental Analysis' },
  { key: 'technical', label: 'Technical Analysis' },
  { key: 'news', label: 'News & Sentiment' },
  { key: 'risk', label: 'Risk Assessment' },
  { key: 'conflicts', label: 'Conflicting Findings' },
  { key: 'limitations', label: 'Limitations' },
  { key: 'sources', label: 'Sources & Timestamps' },
]

function renderFormattedLine(line, idx) {
  const trimmed = line.trim()
  if (!trimmed || trimmed === '---') return null
  if (trimmed.startsWith('# ')) {
    return (
      <h4 key={idx} className="text-lg font-semibold text-slate-100">
        {trimmed.slice(2)}
      </h4>
    )
  }
  if (trimmed.startsWith('## ')) {
    return (
      <h5
        key={idx}
        className="mt-4 pt-3 border-t border-slate-700 text-sm font-semibold text-emerald-400"
      >
        {trimmed.slice(3)}
      </h5>
    )
  }
  if (trimmed.startsWith('> ')) {
    return (
      <p key={idx} className="text-xs text-slate-400 italic">
        {trimmed.slice(2).replace(/\*\*/g, '')}
      </p>
    )
  }

  const clean = trimmed.replace(/\*\*/g, '')
  const badgeMatch = clean.match(/\[(FACT|CALCULATED|MODEL\/AI|FACT \/ CALCULATED)\]/)
  const badge = badgeMatch ? badgeMatch[1] : null
  const badgeStyle =
    badge === 'FACT' || badge === 'FACT / CALCULATED'
      ? 'bg-sky-500/20 text-sky-300 border-sky-500/40'
      : badge === 'CALCULATED'
      ? 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40'
      : 'bg-amber-500/20 text-amber-300 border-amber-500/40'

  const text = badge ? clean.replace(`[${badge}]`, '').replace(/^- /, '').trim() : clean
  return (
    <div key={idx} className="flex items-start gap-2 text-xs text-slate-300 leading-relaxed">
      {badge && (
        <span className={`shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-semibold ${badgeStyle}`}>
          {badge}
        </span>
      )}
      <span>{text}</span>
    </div>
  )
}

export default function ReportViewer({ taskId, ticker }) {
  const [selected, setSelected] = useState(REPORT_SECTIONS.map((s) => s.key))
  const [report, setReport] = useState(null)
  const [loading, setLoading] = useState(true)
  const [downloading, setDownloading] = useState('')
  const [regenerating, setRegenerating] = useState(false)
  const [copied, setCopied] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!taskId || selected.length === 0) return
    let cancelled = false
    setLoading(true)
    setError('')
    api
      .get(`/research/${taskId}/report`, {
        params: { sections: selected.join(',') },
      })
      .then((res) => {
        if (!cancelled) setReport(res.data)
      })
      .catch((err) => {
        if (!cancelled) setError(getErrorMessage(err))
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [taskId, selected])

  function toggleSection(key) {
    setSelected((prev) => {
      if (prev.includes(key)) {
        if (prev.length === 1) return prev // keep at least 1 section
        return prev.filter((k) => k !== key)
      }
      return REPORT_SECTIONS.map((s) => s.key).filter((k) => prev.includes(k) || k === key)
    })
  }

  async function handleDownload(format) {
    setDownloading(format)
    setError('')
    try {
      const res = await api.get(`/research/${taskId}/report/export`, {
        params: { format, sections: selected.join(',') },
        responseType: 'blob',
      })
      const ext = format === 'pdf' ? 'pdf' : 'md'
      const safeTicker = (ticker || 'stock').replace(/\./g, '_')
      const url = window.URL.createObjectURL(new Blob([res.data]))
      const link = document.createElement('a')
      link.href = url
      link.setAttribute('download', `${safeTicker}_research_report.${ext}`)
      document.body.appendChild(link)
      link.click()
      link.remove()
      window.URL.revokeObjectURL(url)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setDownloading('')
    }
  }

  async function handleCopy() {
    if (!report?.report_content) return
    try {
      await navigator.clipboard.writeText(report.report_content)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      setError('Could not copy to clipboard.')
    }
  }

  async function handleRegenerate() {
    setRegenerating(true)
    setError('')
    try {
      await api.post(`/research/${taskId}/report/regenerate`)
      const res = await api.get(`/research/${taskId}/report`, {
        params: { sections: selected.join(',') },
      })
      setReport(res.data)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setRegenerating(false)
    }
  }

  return (
    <div className="rounded-xl bg-slate-900 border border-slate-700 p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h4 className="text-base font-semibold text-emerald-400">
            Generated Research Report {ticker ? `(${ticker})` : ''}
          </h4>
          <p className="text-xs text-slate-400">
            Select which headings to include in your report preview and download.
            {report?.created_at && (
              <span className="ml-2 nt-num text-slate-300">
                Generated {new Date(report.created_at).toLocaleString()}
              </span>
            )}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleRegenerate}
            disabled={regenerating}
            className="rounded-lg border border-slate-600 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-800 disabled:opacity-60"
          >
            {regenerating ? 'Regenerating...' : 'Regenerate'}
          </button>
          <button
            type="button"
            onClick={handleCopy}
            disabled={!report}
            className="rounded-lg border border-slate-600 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-800 disabled:opacity-60"
          >
            {copied ? 'Copied!' : 'Copy Markdown'}
          </button>
          <button
            type="button"
            onClick={() => handleDownload('markdown')}
            disabled={!!downloading}
            className="rounded-lg border border-slate-600 px-3 py-1.5 text-xs font-semibold text-slate-200 hover:bg-slate-800 disabled:opacity-60"
          >
            {downloading === 'markdown' ? 'Exporting...' : 'Download Markdown (.md)'}
          </button>
          <button
            type="button"
            onClick={() => handleDownload('pdf')}
            disabled={!!downloading}
            className="rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-slate-900 hover:bg-emerald-400 disabled:opacity-60"
          >
            {downloading === 'pdf' ? 'Exporting...' : 'Download PDF (.pdf)'}
          </button>
        </div>
      </div>

      {/* Section Customization Checkboxes */}
      <div className="rounded-lg bg-slate-800/80 border border-slate-700 p-3 space-y-2">
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-semibold text-slate-300">
            Include Report Headings ({selected.length}/{REPORT_SECTIONS.length})
          </span>
          <button
            type="button"
            onClick={() => setSelected(REPORT_SECTIONS.map((s) => s.key))}
            className="text-xs text-emerald-400 hover:underline"
          >
            Select all
          </button>
        </div>
        <div className="flex flex-wrap gap-2">
          {REPORT_SECTIONS.map((sec) => {
            const active = selected.includes(sec.key)
            return (
              <label
                key={sec.key}
                className={`flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs cursor-pointer select-none ${
                  active
                    ? 'bg-emerald-500/15 border-emerald-500/40 text-emerald-200'
                    : 'bg-slate-900 border-slate-700 text-slate-400'
                }`}
              >
                <input
                  type="checkbox"
                  checked={active}
                  onChange={() => toggleSection(sec.key)}
                  className="accent-emerald-500"
                />
                <span>{sec.label}</span>
              </label>
            )
          })}
        </div>
      </div>

      {error && (
        <p className="rounded-lg bg-red-500/10 border border-red-500/40 px-3 py-2 text-xs text-red-300">
          {error}
        </p>
      )}

      {loading && <p className="text-xs text-slate-500">Loading report...</p>}

      {!loading && report && (
        <div className="rounded-lg bg-slate-950/60 border border-slate-800 p-4 space-y-1.5 max-h-[480px] overflow-y-auto">
          {report.report_content.split('\n').map((line, i) => renderFormattedLine(line, i))}
        </div>
      )}
    </div>
  )
}
