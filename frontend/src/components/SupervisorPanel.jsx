import { useEffect, useState } from 'react'
import api, { getErrorMessage } from '../api'
import ReportViewer from './ReportViewer'

const STATUS_STYLE = {
  ok: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
  unavailable: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
  failed: 'bg-red-500/20 text-red-300 border-red-500/40',
  Completed: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
  Failed: 'bg-red-500/20 text-red-300 border-red-500/40',
}

export default function SupervisorPanel({ symbol, market, period }) {
  const [detail, setDetail] = useState(null)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    setDetail(null)
    setError('')
  }, [symbol, market])

  async function runOrchestration() {
    setRunning(true)
    setError('')
    try {
      const created = await api.post('/research', {
        ticker: symbol,
        market,
        requested_period: period,
      })
      const taskId = created.data.task_id
      const res = await api.get(`/research/${taskId}`)
      setDetail(res.data)
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setRunning(false)
    }
  }

  return (
    <div className="mt-8 rounded-xl bg-slate-800 p-6 space-y-5 border border-emerald-500/30">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h3 className="text-lg font-semibold text-emerald-400">
            Supervisor Agent (LangGraph Orchestration)
          </h3>
          <p className="mt-1 text-sm text-slate-300">
            Coordinates Fundamental, Technical, and News agents in parallel, passes findings to Risk Analysis, validates outputs, and persists results &amp; sources to PostgreSQL.
          </p>
        </div>
        <button
          type="button"
          onClick={runOrchestration}
          disabled={running}
          className="shrink-0 rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-slate-900 hover:bg-emerald-400 disabled:opacity-60"
        >
          {running ? 'Running Supervisor...' : 'Run & Persist Full Research'}
        </button>
      </div>

      {error && (
        <p className="rounded-lg bg-red-500/10 border border-red-500/40 px-3 py-2 text-sm text-red-300">
          {error}
        </p>
      )}

      {detail && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-slate-900 px-4 py-3 text-sm">
            <div className="flex flex-wrap items-center gap-3">
              <span className="font-semibold text-slate-100">Task #{detail.task_id}</span>
              <span className="text-slate-400">
                {detail.ticker} · {detail.market} · {detail.requested_period}
              </span>
            </div>
            <span
              className={`rounded-md border px-2.5 py-0.5 text-xs font-semibold ${
                STATUS_STYLE[detail.status] || STATUS_STYLE.unavailable
              }`}
            >
              {detail.status}
            </span>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {detail.agent_results.map((ag) => {
              const attempts = ag.output_json?.attempts ?? 1
              return (
                <div
                  key={ag.result_id}
                  className="rounded-lg bg-slate-900 border border-slate-700 p-3 space-y-1.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-slate-100 capitalize">
                      {ag.agent_name}
                    </span>
                    <span
                      className={`rounded border px-2 py-0.5 text-xs capitalize ${
                        STATUS_STYLE[ag.status] || STATUS_STYLE.unavailable
                      }`}
                    >
                      {ag.status}
                    </span>
                  </div>
                  <p className="text-xs text-slate-400">Attempts: {attempts}</p>
                  {ag.error_message && (
                    <p className="text-xs text-amber-300 line-clamp-2">{ag.error_message}</p>
                  )}
                </div>
              )
            })}
          </div>

          {detail.sources?.length > 0 && (
            <div className="rounded-lg bg-slate-900 p-3 text-xs text-slate-400">
              <p className="font-semibold text-slate-200 mb-1">
                Persisted Source Citations ({detail.sources.length})
              </p>
              <ul className="space-y-1">
                {detail.sources.slice(0, 6).map((src) => (
                  <li key={src.source_id} className="truncate">
                    <span className="text-slate-500">[{src.source_type}]</span>{' '}
                    {src.source_url ? (
                      <a
                        href={src.source_url}
                        target="_blank"
                        rel="noreferrer"
                        className="text-slate-300 hover:text-emerald-400 underline decoration-slate-600"
                      >
                        {src.title}
                      </a>
                    ) : (
                      <span className="text-slate-300">{src.title}</span>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}

          <ReportViewer taskId={detail.task_id} ticker={detail.ticker} />
        </div>
      )}
    </div>
  )
}
