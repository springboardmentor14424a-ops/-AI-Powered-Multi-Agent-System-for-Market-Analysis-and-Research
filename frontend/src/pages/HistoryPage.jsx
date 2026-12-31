import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import AppShell from '../components/AppShell'
import api, { getErrorMessage } from '../api'

const STATUS_STYLES = {
  Pending: 'bg-slate-700/60 text-slate-300 border-slate-600',
  Processing: 'bg-amber-500/15 text-amber-300 border-amber-500/40',
  Completed: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40',
  Failed: 'bg-red-500/15 text-red-300 border-red-500/40',
}

export default function HistoryPage() {
  const [tasks, setTasks] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [tickerFilter, setTickerFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('ALL')
  const [marketFilter, setMarketFilter] = useState('ALL')
  const navigate = useNavigate()

  useEffect(() => {
    api
      .get('/research')
      .then((res) => {
        setTasks(res.data)
        setError('')
      })
      .catch((err) => setError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }, [])

  const filtered = tasks.filter((t) => {
    if (tickerFilter.trim() && !t.ticker.toLowerCase().includes(tickerFilter.trim().toLowerCase())) {
      return false
    }
    if (statusFilter !== 'ALL' && t.status !== statusFilter) return false
    if (marketFilter !== 'ALL' && t.market !== marketFilter) return false
    return true
  })

  return (
    <AppShell
      title="Research History"
      subtitle="Review past multi-agent research runs, filter by ticker or status, and open full reports."
      actions={
        <Link to="/market" className="nt-btn nt-btn--primary">
          New Stock Research
        </Link>
      }
    >
      <section className="nt-panel p-5 space-y-4">
        {/* Filters */}
        <div className="grid gap-3 sm:grid-cols-3">
          <input
            value={tickerFilter}
            onChange={(e) => setTickerFilter(e.target.value)}
            placeholder="Filter by ticker (e.g. AAPL, TCS)"
            className="nt-input w-full"
          />
          <select
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="nt-input w-full"
          >
            <option value="ALL">All statuses</option>
            <option value="Completed">Completed</option>
            <option value="Failed">Failed</option>
            <option value="Pending">Pending</option>
          </select>
          <select
            aria-label="Filter by market"
            value={marketFilter}
            onChange={(e) => setMarketFilter(e.target.value)}
            className="nt-input w-full"
          >
            <option value="ALL">All markets</option>
            <option value="NSE">NSE</option>
            <option value="BSE">BSE</option>
            <option value="NASDAQ">NASDAQ</option>
            <option value="NYSE">NYSE</option>
          </select>
        </div>

        {error && (
          <p className="rounded-lg bg-red-500/10 border border-red-500/40 px-3 py-2 text-sm text-red-300">
            {error}
          </p>
        )}

        {loading ? (
          <p className="text-sm text-[var(--color-muted)]">Loading research history...</p>
        ) : filtered.length === 0 ? (
          <div className="rounded-lg bg-[var(--color-paper)] border border-[var(--color-rule)] p-6 text-center space-y-2">
            <p className="text-sm text-[var(--color-ink-2)]">
              {tasks.length === 0
                ? 'No research tasks yet.'
                : 'No research tasks match your current filters.'}
            </p>
            <Link to="/market" className="nt-btn nt-btn--primary inline-flex mt-2">
              Start Stock Research
            </Link>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--color-rule-2)] text-left text-xs text-[var(--color-muted)]">
                  <th className="py-2.5 pr-4 font-medium">Ticker</th>
                  <th className="py-2.5 pr-4 font-medium">Market</th>
                  <th className="py-2.5 pr-4 font-medium">Period</th>
                  <th className="py-2.5 pr-4 font-medium">Created</th>
                  <th className="py-2.5 pr-4 font-medium">Status</th>
                  <th className="py-2.5 font-medium text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--color-rule)]">
                {filtered.map((t) => (
                  <tr key={t.task_id} className="hover:bg-[var(--color-paper-3)]/40">
                    <td className="py-3 pr-4 nt-num font-semibold text-[var(--color-ink)]">
                      {t.ticker}
                    </td>
                    <td className="py-3 pr-4 nt-num text-xs text-[var(--color-ink-2)]">
                      {t.market}
                    </td>
                    <td className="py-3 pr-4 nt-num text-xs text-[var(--color-ink-2)]">
                      {t.requested_period}
                    </td>
                    <td className="py-3 pr-4 nt-num text-xs text-[var(--color-muted)]">
                      {new Date(t.created_at).toLocaleString()}
                    </td>
                    <td className="py-3 pr-4">
                      <span
                        className={`inline-block rounded-md border px-2 py-0.5 text-xs font-medium ${
                          STATUS_STYLES[t.status] || STATUS_STYLES.Pending
                        }`}
                      >
                        {t.status}
                      </span>
                    </td>
                    <td className="py-3 text-right">
                      <button
                        type="button"
                        disabled={t.status !== 'Completed' && t.status !== 'Failed'}
                        onClick={() => navigate(`/market?taskId=${t.task_id}&tab=report`)}
                        className="nt-btn py-1 px-3 text-xs"
                      >
                        Open report
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </AppShell>
  )
}
