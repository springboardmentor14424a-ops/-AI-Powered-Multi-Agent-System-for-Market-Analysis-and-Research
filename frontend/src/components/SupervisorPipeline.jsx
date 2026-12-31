import { useEffect, useState } from 'react'

const STATUS_BADGE = {
  ok: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40',
  unavailable: 'bg-amber-500/15 text-amber-300 border-amber-500/40',
  failed: 'bg-red-500/15 text-red-300 border-red-500/40',
  running: 'bg-sky-500/15 text-sky-300 border-sky-500/40',
  pending: 'bg-slate-700/60 text-slate-300 border-slate-600',
}

function fmtDuration(ms) {
  if (ms === null || ms === undefined) return '—'
  if (ms >= 1000) return `${(ms / 1000).toFixed(2)} s`
  return `${ms} ms`
}

function PipelineNode({ label, status = 'pending', attempts, durationMs, onClick }) {
  const badge = STATUS_BADGE[status] || STATUS_BADGE.pending
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={!onClick}
      className={`w-full text-left rounded-lg border p-3 bg-[var(--color-paper)] border-[var(--color-rule-2)] ${
        onClick ? 'hover:border-[var(--color-accent)] cursor-pointer' : 'cursor-default'
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold text-[var(--color-ink)]">{label}</span>
        <span className={`rounded border px-1.5 py-0.5 text-[10px] capitalize ${badge}`}>
          {status}
        </span>
      </div>
      {(attempts !== undefined || durationMs !== undefined) && (
        <p className="mt-1 text-[11px] text-[var(--color-muted)] nt-num">
          {attempts !== undefined ? `try ${attempts}/3` : ''}
          {attempts !== undefined && durationMs !== undefined ? ' · ' : ''}
          {durationMs !== undefined ? fmtDuration(durationMs) : ''}
        </p>
      )}
    </button>
  )
}

export default function SupervisorPipeline({ running = false, detail, onSelectTab }) {
  const [elapsedMs, setElapsedMs] = useState(0)

  useEffect(() => {
    if (!running) {
      setElapsedMs(0)
      return
    }
    const start = performance.now()
    const id = setInterval(() => {
      setElapsedMs(Math.round(performance.now() - start))
    }, 100)
    return () => clearInterval(id)
  }, [running])

  if (!running && !detail) return null

  const byName = Object.fromEntries(
    (detail?.agent_results || []).map((a) => [a.agent_name, a]),
  )
  const riskConflicts = byName.risk?.output_json?.data?.conflicts || []

  const totalDurationMs =
    running
      ? elapsedMs
      : detail?.created_at && detail?.completed_at
      ? Math.max(0, new Date(detail.completed_at).getTime() - new Date(detail.created_at).getTime())
      : null

  const agentCards = [
    { key: 'fundamental', label: 'Fundamental' },
    { key: 'technical', label: 'Technical' },
    { key: 'news', label: 'News & Sentiment' },
    { key: 'risk', label: 'Risk' },
  ]

  return (
    <div className="nt-panel p-5 space-y-4">
      <div className="border-b border-[var(--color-rule)] pb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-base font-semibold text-[var(--color-ink)]">
            {running
              ? 'Running LangGraph Supervisor...'
              : `Supervisor Run · ${detail.ticker} (Task #${detail.task_id})`}
          </h3>
          <p className="text-xs text-[var(--color-muted)]">
            {running
              ? 'Executing Fundamental, Technical, and News agents in parallel, followed by Risk & Report persistence.'
              : `${detail.market} · ${detail.requested_period} · Completed ${new Date(
                  detail.completed_at || detail.created_at,
                ).toLocaleString()}`}
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          {totalDurationMs !== null && (
            <span className="nt-num text-xs text-[var(--color-ink-2)]">
              {fmtDuration(totalDurationMs)}
            </span>
          )}
          <span
            className={`nt-num text-xs font-medium px-2.5 py-1 rounded border ${
              running
                ? STATUS_BADGE.running
                : detail?.status === 'Completed'
                ? STATUS_BADGE.ok
                : STATUS_BADGE.failed
            }`}
          >
            {running ? 'Running' : detail?.status}
          </span>
        </div>
      </div>

      {/* Progress Bar */}
      <div className="h-1.5 w-full rounded-full bg-[var(--color-paper)] overflow-hidden">
        <div
          className={`h-full transition-all duration-300 ${
            running ? 'bg-sky-400 w-2/3' : 'bg-emerald-500 w-full'
          }`}
        />
      </div>

      {/* Node-by-Node Visual Pipeline */}
      <div className="rounded-lg bg-[var(--color-paper)] border border-[var(--color-rule)] p-4 overflow-x-auto">
        <div className="min-w-[680px] grid grid-cols-11 items-center gap-2">
          <div className="col-span-2">
            <PipelineNode label="Market Data" status="ok" />
          </div>
          <div className="col-span-1 text-center text-[var(--color-muted)] text-xs nt-num">
            -&gt;
          </div>
          <div className="col-span-3 space-y-2">
            <PipelineNode
              label="Fundamental"
              status={running ? 'running' : byName.fundamental?.status || 'pending'}
              attempts={running ? undefined : byName.fundamental?.output_json?.attempts ?? 1}
              durationMs={running ? undefined : byName.fundamental?.output_json?.duration_ms}
              onClick={running ? undefined : () => onSelectTab?.('fundamental')}
            />
            <PipelineNode
              label="Technical"
              status={running ? 'running' : byName.technical?.status || 'pending'}
              attempts={running ? undefined : byName.technical?.output_json?.attempts ?? 1}
              durationMs={running ? undefined : byName.technical?.output_json?.duration_ms}
              onClick={running ? undefined : () => onSelectTab?.('technical')}
            />
            <PipelineNode
              label="News & Sentiment"
              status={running ? 'running' : byName.news?.status || 'pending'}
              attempts={running ? undefined : byName.news?.output_json?.attempts ?? 1}
              durationMs={running ? undefined : byName.news?.output_json?.duration_ms}
              onClick={running ? undefined : () => onSelectTab?.('news')}
            />
          </div>
          <div className="col-span-1 text-center text-[var(--color-muted)] text-xs nt-num">
            -&gt;
          </div>
          <div className="col-span-2">
            <PipelineNode
              label="Risk & Conflicts"
              status={running ? 'pending' : byName.risk?.status || 'pending'}
              attempts={running ? undefined : byName.risk?.output_json?.attempts ?? 1}
              durationMs={running ? undefined : byName.risk?.output_json?.duration_ms}
              onClick={running ? undefined : () => onSelectTab?.('risk')}
            />
          </div>
          <div className="col-span-1 text-center text-[var(--color-muted)] text-xs nt-num">
            -&gt;
          </div>
          <div className="col-span-1">
            <PipelineNode
              label="Report"
              status={running ? 'pending' : detail?.status === 'Completed' ? 'ok' : 'failed'}
              onClick={running ? undefined : () => onSelectTab?.('report')}
            />
          </div>
        </div>
      </div>

      {/* 4-Card Agent Summary Row (Attempts, Duration, View Result) */}
      {!running && detail && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {agentCards.map((c) => {
            const ag = byName[c.key]
            const status = ag?.status || 'pending'
            const attempts = ag?.output_json?.attempts ?? 1
            const durationMs = ag?.output_json?.duration_ms
            return (
              <div
                key={c.key}
                className="rounded-lg bg-[var(--color-paper)] border border-[var(--color-rule)] p-3.5 space-y-2"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-[var(--color-ink)]">{c.label}</span>
                  <span
                    className={`rounded border px-2 py-0.5 text-[11px] capitalize ${
                      STATUS_BADGE[status] || STATUS_BADGE.pending
                    }`}
                  >
                    {status}
                  </span>
                </div>
                <div className="flex items-center justify-between text-xs text-[var(--color-muted)] nt-num">
                  <span>Attempts: {attempts}/3</span>
                  <span>Duration: {fmtDuration(durationMs)}</span>
                </div>
                <button
                  type="button"
                  onClick={() => onSelectTab?.(c.key)}
                  className="text-xs font-medium text-[var(--color-accent)] hover:underline"
                >
                  View result
                </button>
              </div>
            )
          })}
        </div>
      )}

      {!running && riskConflicts.length > 0 && (
        <div className="rounded-lg bg-amber-500/10 border border-amber-500/30 p-3 space-y-1.5">
          <p className="text-xs font-semibold text-amber-300">
            Cross-Agent Conflicts Detected ({riskConflicts.length})
          </p>
          <ul className="space-y-1 text-xs text-amber-200/90">
            {riskConflicts.map((c, i) => (
              <li key={i}>
                <span className="font-semibold">{c.title}:</span> {c.detail}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
