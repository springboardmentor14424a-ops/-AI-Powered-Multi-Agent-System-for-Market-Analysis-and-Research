import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import AppShell from '../components/AppShell'
import { useAuth } from '../context/AuthContext'
import api, { getErrorMessage } from '../api'

const STATUS_BADGE = {
  Completed: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40',
  Failed: 'bg-red-500/15 text-red-300 border-red-500/40',
  Pending: 'bg-slate-700/60 text-slate-300 border-slate-600',
  Processing: 'bg-amber-500/15 text-amber-300 border-amber-500/40',
}

function marketFrom(symbol, exchange = '') {
  if (symbol.endsWith('.NS')) return 'NSE'
  if (symbol.endsWith('.BO')) return 'BSE'
  if (/nyse/i.test(exchange)) return 'NYSE'
  return 'NASDAQ'
}

export default function Dashboard() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [prefs, setPrefs] = useState(null)
  const [lists, setLists] = useState([])
  const [activeListId, setActiveListId] = useState(null)
  const [watchlistItems, setWatchlistItems] = useState([])
  const [tasks, setTasks] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  // Quick Search & Launch Bar state
  const [query, setQuery] = useState('')
  const [searchResults, setSearchResults] = useState([])
  const [searching, setSearching] = useState(false)
  const [launchingTicker, setLaunchingTicker] = useState('')

  useEffect(() => {
    let cancelled = false
    Promise.allSettled([
      api.get('/preferences'),
      api.get('/watchlist/lists'),
      api.get('/research'),
    ]).then(async ([pRes, lRes, rRes]) => {
      if (cancelled) return
      if (pRes.status === 'fulfilled') setPrefs(pRes.value.data)
      if (lRes.status === 'fulfilled') {
        const fetchedLists = lRes.value.data
        setLists(fetchedLists)
        if (fetchedLists.length > 0) {
          const firstId = fetchedLists[0].watchlist_id
          setActiveListId(firstId)
          try {
            const wRes = await api.get('/watchlist', { params: { watchlist_id: firstId } })
            if (!cancelled) setWatchlistItems(wRes.data)
          } catch {
            /* handled gracefully */
          }
        }
      }
      if (rRes.status === 'fulfilled') setTasks(rRes.value.data)
      else setError(getErrorMessage(rRes.reason))
      setLoading(false)
    })
    return () => {
      cancelled = true
    }
  }, [])

  async function switchWatchlistTab(listId) {
    setActiveListId(listId)
    try {
      const res = await api.get('/watchlist', { params: { watchlist_id: listId } })
      setWatchlistItems(res.data)
    } catch (err) {
      setError(getErrorMessage(err))
    }
  }

  async function handleQuickSearch(e) {
    e.preventDefault()
    if (!query.trim()) return
    setSearching(true)
    setError('')
    try {
      const res = await api.get('/stocks/search', { params: { q: query.trim() } })
      setSearchResults(res.data)
      if (res.data.length === 0) setError('No matching stocks found.')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSearching(false)
    }
  }

  async function handleRunFullResearch(r) {
    setLaunchingTicker(r.symbol)
    setError('')
    try {
      const created = await api.post('/research', {
        ticker: r.symbol,
        market: marketFrom(r.symbol, r.exchange),
        requested_period: prefs?.default_period || '1Y',
      })
      navigate(`/market?taskId=${created.data.task_id}&tab=report`)
    } catch (err) {
      setError(getErrorMessage(err))
      setLaunchingTicker('')
    }
  }

  const completedCount = tasks.filter((t) => t.status === 'Completed').length

  return (
    <AppShell
      title={`Welcome, ${user.full_name}`}
      subtitle="Overview of your watchlists, recent multi-agent research runs, and active market settings."
      actions={
        <Link to="/market" className="nt-btn nt-btn--primary">
          Start Stock Research
        </Link>
      }
    >
      {/* Quick Search & Launch Bar */}
      <section className="nt-panel p-5 space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <h2 className="text-base font-semibold text-[var(--color-ink)]">
            Quick Search &amp; Launch Research
          </h2>
          <span className="text-xs text-[var(--color-muted)]">
            Search any ticker to open its workspace or run all 4 agents in one click
          </span>
        </div>

        <form onSubmit={handleQuickSearch} className="flex flex-col sm:flex-row gap-2.5">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search company or ticker (e.g. AAPL, TCS, INFY)..."
            className="nt-input flex-1 min-w-0"
          />
          <button type="submit" disabled={searching} className="nt-btn nt-btn--primary shrink-0">
            {searching ? 'Searching...' : 'Search'}
          </button>
        </form>

        {searchResults.length > 0 && (
          <ul className="border-t border-[var(--color-rule)] divide-y divide-[var(--color-rule)]">
            {searchResults.slice(0, 6).map((r) => (
              <li
                key={r.symbol}
                className="py-2.5 flex flex-wrap items-center justify-between gap-3"
              >
                <div className="min-w-0">
                  <span className="nt-num font-semibold text-[var(--color-accent)]">{r.symbol}</span>
                  <span className="ml-2 text-sm text-[var(--color-ink-2)]">{r.name}</span>
                  <span className="ml-2 nt-num text-xs text-[var(--color-muted)]">{r.exchange}</span>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <Link
                    to={`/market?ticker=${encodeURIComponent(r.symbol)}`}
                    className="nt-btn py-1 px-2.5 text-xs"
                  >
                    Open Workspace
                  </Link>
                  <button
                    type="button"
                    disabled={launchingTicker === r.symbol}
                    onClick={() => handleRunFullResearch(r)}
                    className="nt-btn nt-btn--primary py-1 px-2.5 text-xs"
                  >
                    {launchingTicker === r.symbol ? 'Running...' : 'Run Full Research'}
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Research Summary Metrics */}
      <section className="grid gap-4 sm:grid-cols-3">
        <div className="nt-panel p-5">
          <p className="text-xs text-[var(--color-muted)]">Watchlists</p>
          <p className="mt-1 nt-num text-2xl font-semibold text-[var(--color-ink)]">
            {lists.length}
          </p>
          <Link to="/watchlist" className="mt-2 inline-block text-xs text-[var(--color-accent)] hover:underline">
            Manage watchlists
          </Link>
        </div>
        <div className="nt-panel p-5">
          <p className="text-xs text-[var(--color-muted)]">Completed Reports</p>
          <p className="mt-1 nt-num text-2xl font-semibold text-[var(--color-accent)]">
            {completedCount}
          </p>
          <Link to="/history" className="mt-2 inline-block text-xs text-[var(--color-accent)] hover:underline">
            View research history ({tasks.length})
          </Link>
        </div>
        <div className="nt-panel p-5">
          <p className="text-xs text-[var(--color-muted)]">Active Market &amp; Period</p>
          <p className="mt-1 nt-num text-2xl font-semibold text-[var(--color-ink)]">
            {prefs ? `${prefs.market} / ${prefs.default_period}` : '—'}
          </p>
          <Link to="/preferences" className="mt-2 inline-block text-xs text-[var(--color-accent)] hover:underline">
            Update preferences
          </Link>
        </div>
      </section>

      {error && (
        <p className="rounded-lg bg-red-500/10 border border-red-500/40 px-4 py-2 text-sm text-red-300">
          {error}
        </p>
      )}

      {/* Two-Column Activity & Watchlist Preview */}
      <section className="grid gap-6 lg:grid-cols-12 items-start">
        <div className="lg:col-span-7 nt-panel p-5 space-y-4">
          <div className="flex items-center justify-between border-b border-[var(--color-rule)] pb-3">
            <h2 className="text-lg font-semibold text-[var(--color-ink)]">
              Recent Research Activity
            </h2>
            <Link to="/history" className="text-xs text-[var(--color-accent)] hover:underline">
              View all
            </Link>
          </div>

          {loading ? (
            <p className="text-sm text-[var(--color-muted)]">Loading activity...</p>
          ) : tasks.length === 0 ? (
            <div className="rounded-lg bg-[var(--color-paper)] border border-[var(--color-rule)] p-5 text-center space-y-2">
              <p className="text-sm text-[var(--color-muted)]">
                No research tasks yet. Search a company above to run all four agents.
              </p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-[var(--color-rule)] text-left text-xs text-[var(--color-muted)]">
                    <th className="py-2 pr-3 font-medium">Ticker</th>
                    <th className="py-2 pr-3 font-medium">Market</th>
                    <th className="py-2 pr-3 font-medium">Status</th>
                    <th className="py-2 font-medium text-right">Report</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--color-rule)]">
                  {tasks.slice(0, 5).map((t) => (
                    <tr key={t.task_id}>
                      <td className="py-2.5 pr-3 nt-num font-semibold text-[var(--color-ink)]">
                        {t.ticker}
                      </td>
                      <td className="py-2.5 pr-3 nt-num text-xs text-[var(--color-muted)]">
                        {t.market}
                      </td>
                      <td className="py-2.5 pr-3">
                        <span
                          className={`inline-block rounded border px-2 py-0.5 text-xs ${
                            STATUS_BADGE[t.status] || STATUS_BADGE.Pending
                          }`}
                        >
                          {t.status}
                        </span>
                      </td>
                      <td className="py-2.5 text-right">
                        <button
                          type="button"
                          disabled={t.status !== 'Completed' && t.status !== 'Failed'}
                          onClick={() => navigate(`/market?taskId=${t.task_id}&tab=report`)}
                          className="nt-btn py-1 px-2.5 text-xs"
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
        </div>

        <div className="lg:col-span-5 nt-panel p-5 space-y-4">
          <div className="flex items-center justify-between border-b border-[var(--color-rule)] pb-3">
            <h2 className="text-lg font-semibold text-[var(--color-ink)]">Watchlist Preview</h2>
            <Link to="/watchlist" className="text-xs text-[var(--color-accent)] hover:underline">
              Manage
            </Link>
          </div>

          {lists.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {lists.map((l) => (
                <button
                  key={l.watchlist_id}
                  type="button"
                  onClick={() => switchWatchlistTab(l.watchlist_id)}
                  className={`rounded-md px-2.5 py-1 text-xs transition ${
                    l.watchlist_id === activeListId
                      ? 'bg-[var(--color-accent)] text-[var(--color-accent-ink)] font-semibold'
                      : 'bg-[var(--color-paper)] text-[var(--color-ink-2)] border border-[var(--color-rule-2)] hover:bg-[var(--color-paper-3)]'
                  }`}
                >
                  {l.name} ({l.item_count})
                </button>
              ))}
            </div>
          )}

          {loading ? (
            <p className="text-sm text-[var(--color-muted)]">Loading watchlist...</p>
          ) : watchlistItems.length === 0 ? (
            <p className="text-sm text-[var(--color-muted)]">
              No saved stocks in this list. Add tickers on the Watchlist page.
            </p>
          ) : (
            <ul className="divide-y divide-[var(--color-rule)]">
              {watchlistItems.slice(0, 6).map((item) => (
                <li key={item.saved_stock_id} className="py-2.5 flex items-center justify-between gap-2">
                  <span className="nt-num font-semibold text-sm text-[var(--color-ink)]">
                    {item.ticker}
                  </span>
                  <Link
                    to={`/market?ticker=${encodeURIComponent(item.ticker)}`}
                    className="nt-btn py-1 px-2.5 text-xs"
                  >
                    Research
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>
    </AppShell>
  )
}
