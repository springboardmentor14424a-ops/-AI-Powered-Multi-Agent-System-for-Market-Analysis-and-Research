import { useEffect, useState } from 'react'
import api, { getErrorMessage } from '../api'

export default function SourcesTab({ supervisorDetail }) {
  const [recentLog, setRecentLog] = useState([])
  const [error, setError] = useState('')

  const taskSources = supervisorDetail?.sources || []

  useEffect(() => {
    if (taskSources.length > 0) return
    api
      .get('/stocks/sources/log')
      .then((res) => setRecentLog(res.data))
      .catch((err) => setError(getErrorMessage(err)))
  }, [taskSources.length])

  const rows = taskSources.length > 0 ? taskSources : recentLog

  return (
    <div className="nt-panel p-6 space-y-4">
      <div className="border-b border-[var(--color-rule)] pb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-lg font-semibold text-[var(--color-ink)]">
          {taskSources.length > 0
            ? `Task #${supervisorDetail.task_id} Source Citations`
            : 'Recent Retrieved Data Sources'}
        </h3>
        <span className="nt-num text-xs text-[var(--color-muted)]">{rows.length} records</span>
      </div>

      {error && (
        <p className="rounded-lg bg-red-500/10 border border-red-500/40 px-3 py-2 text-sm text-red-300">
          {error}
        </p>
      )}

      {rows.length === 0 ? (
        <p className="text-sm text-[var(--color-muted)]">
          No source documents logged yet. Run research on a stock to record its source URLs and timestamps.
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-[var(--color-rule-2)] text-left text-xs text-[var(--color-muted)]">
                <th className="py-2 pr-3 font-medium">Type</th>
                <th className="py-2 pr-3 font-medium">Title / Source</th>
                <th className="py-2 pr-3 font-medium">URL</th>
                <th className="py-2 font-medium text-right">Retrieved</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--color-rule)]">
              {rows.map((src) => (
                <tr key={src.source_id}>
                  <td className="py-2.5 pr-3 nt-num text-xs text-[var(--color-muted)]">
                    {src.source_type}
                  </td>
                  <td className="py-2.5 pr-3 text-[var(--color-ink)]">{src.title}</td>
                  <td className="py-2.5 pr-3 text-xs">
                    {src.source_url ? (
                      <a
                        href={src.source_url}
                        target="_blank"
                        rel="noreferrer"
                        className="text-[var(--color-accent)] hover:underline"
                      >
                        Open source
                      </a>
                    ) : (
                      <span className="text-[var(--color-muted)]">—</span>
                    )}
                  </td>
                  <td className="py-2.5 nt-num text-xs text-right text-[var(--color-muted)]">
                    {new Date(src.retrieved_at).toLocaleString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
