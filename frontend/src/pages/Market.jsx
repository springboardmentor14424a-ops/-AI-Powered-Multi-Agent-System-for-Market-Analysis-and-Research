import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import Plotly from 'plotly.js-dist-min'
import AppShell from '../components/AppShell'
import api, { getErrorMessage } from '../api'
import CompanyInfo from '../components/CompanyInfo'
import FundamentalAnalysis from '../components/FundamentalAnalysis'
import TechnicalAnalysis from '../components/TechnicalAnalysis'
import NewsAnalysis from '../components/NewsAnalysis'
import RiskAnalysis from '../components/RiskAnalysis'
import SupervisorPipeline from '../components/SupervisorPipeline'
import ReportViewer from '../components/ReportViewer'
import SourcesTab from '../components/SourcesTab'
import CompareStocks from '../components/CompareStocks'
import { currencySymbol } from '../utils/currency'
import PanelErrorBoundary from '../components/ui/PanelErrorBoundary'
import SkeletonCard from '../components/ui/SkeletonCard'

const PERIODS = ['1M', '3M', '6M', '1Y', '5Y']

const TABS = [
  { key: 'overview', label: 'Overview' },
  { key: 'fundamental', label: 'Fundamental' },
  { key: 'technical', label: 'Technical' },
  { key: 'news', label: 'News & Sentiment' },
  { key: 'risk', label: 'Risk' },
  { key: 'report', label: 'Report' },
  { key: 'sources', label: 'Sources' },
  { key: 'compare', label: 'Compare' },
]

function marketFrom(symbol, exchange = '') {
  if (symbol.endsWith('.NS')) return 'NSE'
  if (symbol.endsWith('.BO')) return 'BSE'
  if (/nyse/i.test(exchange)) return 'NYSE'
  return 'NASDAQ'
}

export default function Market() {
  const [searchParams, setSearchParams] = useSearchParams()
  const [query, setQuery] = useState('')
  const [results, setResults] = useState([])
  const [searching, setSearching] = useState(false)
  const [selected, setSelected] = useState(null)
  const [period, setPeriod] = useState('1Y')
  const [preferredMarket, setPreferredMarket] = useState('NSE')
  const [activeTab, setActiveTab] = useState('overview')
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const [supervisorDetail, setSupervisorDetail] = useState(null)
  const [runningSupervisor, setRunningSupervisor] = useState(false)
  const [supervisorError, setSupervisorError] = useState('')
  const [exporting, setExporting] = useState('')
  const [verdicts, setVerdicts] = useState(null)
  const [simulateMode, setSimulateMode] = useState('none')

  const priceRef = useRef(null)
  const volumeRef = useRef(null)

  useEffect(() => {
    api
      .get('/preferences')
      .then((res) => {
        setPeriod(res.data.default_period)
        setPreferredMarket(res.data.market)
      })
      .catch(() => {})
  }, [])

  // Support deep-linking via ?taskId=...&tab=... or ?ticker=...
  useEffect(() => {
    const taskIdParam = searchParams.get('taskId')
    const tickerParam = searchParams.get('ticker')
    const tabParam = searchParams.get('tab')
    if (tabParam && TABS.some((t) => t.key === tabParam)) {
      setActiveTab(tabParam)
    }

    if (taskIdParam) {
      let cancelled = false
      api
        .get(`/research/${taskIdParam}`)
        .then((res) => {
          if (cancelled) return
          const task = res.data
          setSupervisorDetail(task)
          setPeriod(task.requested_period || '1Y')
          setSelected({
            symbol: task.ticker,
            name: task.ticker,
            market: task.market,
          })
        })
        .catch((err) => {
          if (!cancelled) setSupervisorError(getErrorMessage(err))
        })
      const cur = selected ? currencySymbol(selected.market, selected.symbol) : '$'

  return () => {
        cancelled = true
      }
    }

    if (tickerParam) {
      setSelected({
        symbol: tickerParam.toUpperCase(),
        name: tickerParam.toUpperCase(),
        market: tickerParam.endsWith('.NS')
          ? 'NSE'
          : tickerParam.endsWith('.BO')
          ? 'BSE'
          : preferredMarket,
      })
    }
  }, [searchParams, preferredMarket])

  async function handleSearch(e) {
    e.preventDefault()
    if (!query.trim()) return
    setError('')
    setSearching(true)
    try {
      const res = await api.get('/stocks/search', { params: { q: query } })
      setResults(res.data)
      if (res.data.length === 0) setError('No matching stocks found.')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSearching(false)
    }
  }

  function selectStock(r) {
    setSelected({ symbol: r.symbol, name: r.name, market: marketFrom(r.symbol, r.exchange) })
    setResults([])
    setSupervisorDetail(null)
    setSupervisorError('')
    setActiveTab('overview')
    setSearchParams({})
  }

  function switchTab(key) {
    setActiveTab(key)
    if (supervisorDetail?.task_id) {
      setSearchParams({ taskId: String(supervisorDetail.task_id), tab: key })
    }
  }

  useEffect(() => {
    if (!selected) return
    let cancelled = false
    setLoading(true)
    setError('')
    api
      .get(`/stocks/${encodeURIComponent(selected.symbol)}/history`, {
        params: { market: selected.market, period },
      })
      .then((res) => {
        if (!cancelled) setData(res.data)
      })
      .catch((err) => {
        if (!cancelled) {
          setData(null)
          setError(getErrorMessage(err))
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    const cur = selected ? currencySymbol(selected.market, selected.symbol) : '$'

  return () => {
      cancelled = true
    }
  }, [selected, period])

  // Populate 4-pill Agent Verdict Strip (from Supervisor detail if loaded, else quick parallel fetch)
  useEffect(() => {
    if (!selected) {
      setVerdicts(null)
      return
    }
    if (supervisorDetail?.agent_results?.length) {
      const byName = Object.fromEntries(
        supervisorDetail.agent_results.map((a) => [a.agent_name, a.output_json?.data]),
      )
      const f = byName.fundamental
      const t = byName.technical
      const n = byName.news
      const r = byName.risk
      setVerdicts({
        fundamental: f?.ml_outlook?.available
          ? f.ml_outlook.prediction
          : f?.profitability?.net_margin != null
          ? `Margin ${(f.profitability.net_margin * 100).toFixed(1)}%`
          : 'Unavailable',
        technical: t?.analysis
          ? `${t.analysis.trend} (${t.analysis.score > 0 ? '+' : ''}${t.analysis.score}/6)`
          : 'Unavailable',
        news: n?.available
          ? `${n.overall_sentiment} (${n.article_count} articles)`
          : 'Unavailable',
        risk: r
          ? `${String(r.risk_level || 'unknown').toUpperCase()} (${r.risk_score}/100)`
          : 'Unavailable',
      })
      return
    }

    let cancelled = false
    const enc = encodeURIComponent(selected.symbol)
    Promise.allSettled([
      api.get(`/fundamental/${enc}`, { params: { market: selected.market } }),
      api.get(`/stocks/${enc}/technical`, { params: { market: selected.market, period } }),
      api.get(`/news/${enc}`, { params: { market: selected.market } }),
      api.get(`/risk/${enc}`, { params: { market: selected.market } }),
    ]).then(([fRes, tRes, nRes, rRes]) => {
      if (cancelled) return
      const f = fRes.status === 'fulfilled' ? fRes.value.data : null
      const t = tRes.status === 'fulfilled' ? tRes.value.data : null
      const n = nRes.status === 'fulfilled' ? nRes.value.data : null
      const r = rRes.status === 'fulfilled' ? rRes.value.data : null
      setVerdicts({
        fundamental: f?.ml_outlook?.available
          ? f.ml_outlook.prediction
          : f?.profitability?.net_margin != null
          ? `Margin ${(f.profitability.net_margin * 100).toFixed(1)}%`
          : 'Unavailable',
        technical: t?.analysis
          ? `${t.analysis.trend} (${t.analysis.score > 0 ? '+' : ''}${t.analysis.score}/6)`
          : 'Unavailable',
        news: n?.available
          ? `${n.overall_sentiment} (${n.article_count} articles)`
          : 'Unavailable',
        risk: r
          ? `${String(r.risk_level || 'unknown').toUpperCase()} (${r.risk_score}/100)`
          : 'Unavailable',
      })
    })
    const cur = selected ? currencySymbol(selected.market, selected.symbol) : '$'

  return () => {
      cancelled = true
    }
  }, [selected, period, supervisorDetail])

  useEffect(() => {
    const priceEl = priceRef.current
    const volumeEl = volumeRef.current
    if (!data || !priceEl || !volumeEl || activeTab !== 'overview') return

    const p = data.prices
    const dates = p.map((x) => x.date)
    const base = {
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: 'rgba(0,0,0,0)',
      font: { color: '#cbd5e1' },
      margin: { l: 55, r: 20, t: 40, b: 30 },
      xaxis: { rangeslider: { visible: false }, gridcolor: '#1e293b' },
      yaxis: { gridcolor: '#1e293b' },
    }
    const config = { responsive: true, displaylogo: false }

    Plotly.newPlot(
      priceEl,
      [
        {
          type: 'candlestick',
          x: dates,
          open: p.map((x) => x.open),
          high: p.map((x) => x.high),
          low: p.map((x) => x.low),
          close: p.map((x) => x.close),
          increasing: { line: { color: '#10b981' } },
          decreasing: { line: { color: '#ef4444' } },
        },
      ],
      { ...base, title: { text: `${data.symbol} price (${data.period})` }, height: 360 },
      config,
    )
    Plotly.newPlot(
      volumeEl,
      [{ type: 'bar', x: dates, y: p.map((x) => x.volume), marker: { color: '#334155' } }],
      { ...base, title: { text: 'Volume' }, height: 180 },
      config,
    )

    const cur = selected ? currencySymbol(selected.market, selected.symbol) : '$'

  return () => {
      Plotly.purge(priceEl)
      Plotly.purge(volumeEl)
    }
  }, [data, activeTab])

  async function runSupervisor() {
    if (!selected) return null
    setRunningSupervisor(true)
    setSupervisorError('')
    try {
      const created = await api.post('/research', {
        ticker: selected.symbol,
        market: selected.market,
        requested_period: period,
        simulate_mode: simulateMode,
      })
      const taskId = created.data.task_id
      const res = await api.get(`/research/${taskId}`)
      setSupervisorDetail(res.data)
      setSearchParams({ taskId: String(taskId), tab: activeTab })
      return res.data
    } catch (err) {
      setSupervisorError(getErrorMessage(err))
      return null
    } finally {
      setRunningSupervisor(false)
    }
  }

  async function handleExport(format) {
    if (!selected) return
    setExporting(format)
    setSupervisorError('')
    try {
      let task = supervisorDetail
      if (!task) {
        task = await runSupervisor()
      }
      if (!task) return
      const res = await api.get(`/research/${task.task_id}/report/export`, {
        params: { format },
        responseType: 'blob',
      })
      const ext = format === 'pdf' ? 'pdf' : 'md'
      const safeTicker = selected.symbol.replace(/\./g, '_')
      const url = window.URL.createObjectURL(new Blob([res.data]))
      const link = document.createElement('a')
      link.href = url
      link.setAttribute('download', `${safeTicker}_research_report.${ext}`)
      document.body.appendChild(link)
      link.click()
      link.remove()
      window.URL.revokeObjectURL(url)
    } catch (err) {
      setSupervisorError(getErrorMessage(err))
    } finally {
      setExporting('')
    }
  }

  let stats = null
  if (data && data.prices.length > 0) {
    const p = data.prices
    const first = p[0].close
    const last = p[p.length - 1].close
    const change = ((last - first) / first) * 100
    stats = {
      last,
      change,
      high: Math.max(...p.map((x) => x.high)),
      low: Math.min(...p.map((x) => x.low)),
    }
  }

  const cur = selected ? currencySymbol(selected.market, selected.symbol) : '$'

  return (
    <AppShell
      title="Stock Research"
      subtitle="Search any NSE, BSE, NASDAQ, or NYSE stock to inspect all four agents, run the Supervisor, and export reports."
    >
      {/* Search Bar */}
      <section className="nt-panel p-5">
        <form onSubmit={handleSearch} className="flex flex-col sm:flex-row gap-3">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search company or ticker (e.g. Apple, TCS, Reliance)"
            className="nt-input flex-1 min-w-0"
          />
          <button type="submit" disabled={searching} className="nt-btn nt-btn--primary shrink-0">
            {searching ? 'Searching...' : 'Search Stocks'}
          </button>
        </form>

        {results.length > 0 && (
          <ul className="mt-4 border-t border-[var(--color-rule)] divide-y divide-[var(--color-rule)]">
            {results.map((r) => (
              <li key={r.symbol}>
                <button
                  onClick={() => selectStock(r)}
                  className="w-full text-left px-3 py-2.5 hover:bg-[var(--color-paper-3)] flex justify-between items-center rounded"
                >
                  <span>
                    <span className="nt-num font-semibold text-[var(--color-accent)]">{r.symbol}</span>
                    <span className="ml-2 text-sm text-[var(--color-ink-2)]">{r.name}</span>
                  </span>
                  <span className="nt-num text-xs text-[var(--color-muted)]">{r.exchange}</span>
                </button>
              </li>
            ))}
          </ul>
        )}

        {error && (
          <p className="mt-3 rounded-lg bg-red-500/10 border border-red-500/40 px-3 py-2 text-sm text-red-300">
            {error}
          </p>
        )}
      </section>

      {!selected && (
        <section className="nt-panel p-8 text-center space-y-2">
          <h2 className="text-lg font-semibold text-[var(--color-ink)]">Select a stock to begin</h2>
          <p className="text-sm text-[var(--color-muted)] max-w-lg mx-auto">
            Enter a company name or ticker above to load OHLCV charts, Fundamental, Technical, News &amp; Sentiment, Risk Analysis, and Supervisor reports.
          </p>
        </section>
      )}

      {selected && (
        <>
          {/* Persistent Stock Header */}
          <section className="nt-panel p-5 space-y-4">
            <div className="flex flex-col xl:flex-row xl:items-center justify-between gap-4">
              <div className="flex flex-wrap items-baseline gap-3">
                <h2 className="text-2xl font-semibold text-[var(--color-ink)] nt-num">
                  {selected.symbol}
                </h2>
                {selected.name !== selected.symbol && (
                  <span className="text-base text-[var(--color-ink-2)]">{selected.name}</span>
                )}
                <span className="nt-num text-xs rounded border border-[var(--color-rule-2)] bg-[var(--color-paper)] px-2 py-0.5 text-[var(--color-ink-2)]">
                  {selected.market}
                </span>
                {stats && (
                  <span className="nt-num text-sm text-[var(--color-ink)]">
                    Close {cur}{stats.last.toFixed(2)}{' '}
                    <span className={stats.change >= 0 ? 'text-emerald-400' : 'text-red-400'}>
                      ({stats.change >= 0 ? '+' : ''}
                      {stats.change.toFixed(2)}%)
                    </span>
                  </span>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <div className="flex rounded-lg border border-[var(--color-rule-2)] overflow-hidden">
                  {PERIODS.map((p) => (
                    <button
                      key={p}
                      onClick={() => setPeriod(p)}
                      className={`px-2.5 py-1.5 text-xs nt-num ${
                        period === p
                          ? 'bg-[var(--color-accent)] text-[var(--color-accent-ink)] font-semibold'
                          : 'bg-[var(--color-paper)] text-[var(--color-ink-2)] hover:bg-[var(--color-paper-3)]'
                      }`}
                    >
                      {p}
                    </button>
                  ))}
                </div>
                <select
                  aria-label="Demo failure recovery mode"
                  value={simulateMode}
                  onChange={(e) => setSimulateMode(e.target.value)}
                  className="nt-input py-1.5 text-xs"
                >
                  <option value="none">Live run</option>
                  <option value="transient_news_retry">Demo: Retry (2/3)</option>
                  <option value="missing_news">Demo: Missing news</option>
                </select>
                <button
                  type="button"
                  onClick={runSupervisor}
                  disabled={runningSupervisor}
                  className="nt-btn nt-btn--primary"
                >
                  {runningSupervisor ? 'Running Supervisor...' : 'Run & Persist Full Research'}
                </button>
                <button
                  type="button"
                  onClick={() => handleExport('markdown')}
                  disabled={!!exporting || runningSupervisor}
                  className="nt-btn"
                >
                  {exporting === 'markdown' ? 'Exporting...' : 'Export Markdown'}
                </button>
                <button
                  type="button"
                  onClick={() => handleExport('pdf')}
                  disabled={!!exporting || runningSupervisor}
                  className="nt-btn"
                >
                  {exporting === 'pdf' ? 'Exporting...' : 'Export PDF'}
                </button>
              </div>
            </div>

            {runningSupervisor && (
              <div className="rounded-lg bg-emerald-500/10 border border-emerald-500/30 px-3 py-2 text-xs text-emerald-300">
                Running LangGraph Supervisor: executing Fundamental, Technical, and News agents in parallel, then Risk Analysis and Report persistence...
              </div>
            )}

            {supervisorError && (
              <p className="rounded-lg bg-red-500/10 border border-red-500/40 px-3 py-2 text-sm text-red-300">
                {supervisorError}
              </p>
            )}
          </section>

          {/* Sticky 8-Tab Bar */}
          <nav
            aria-label="Stock research sections"
            className="sticky top-0 z-30 bg-[var(--color-paper-2)] border border-[var(--color-rule)] rounded-lg px-3 flex overflow-x-auto gap-1"
          >
            {TABS.map((t) => (
              <button
                key={t.key}
                type="button"
                onClick={() => switchTab(t.key)}
                className={`nt-tab ${activeTab === t.key ? 'nt-tab--active' : ''}`}
              >
                {t.label}
              </button>
            ))}
          </nav>

          {/* 4-Pill Agent Verdict Strip */}
          {verdicts && (
            <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
              {[
                { key: 'fundamental', label: 'Fundamental', val: verdicts.fundamental },
                { key: 'technical', label: 'Technical', val: verdicts.technical },
                { key: 'news', label: 'News', val: verdicts.news },
                { key: 'risk', label: 'Risk', val: verdicts.risk },
              ].map((pill) => (
                <button
                  key={pill.key}
                  type="button"
                  onClick={() => switchTab(pill.key)}
                  className="nt-panel px-3.5 py-2.5 text-left hover:border-[var(--color-accent)] transition-colors flex items-center justify-between gap-2"
                >
                  <span className="text-xs text-[var(--color-muted)]">{pill.label}</span>
                  <span className="nt-num text-xs font-semibold text-[var(--color-ink)] truncate capitalize">
                    {pill.val}
                  </span>
                </button>
              ))}
            </div>
          )}

          {/* Supervisor Pipeline Visualizer (shown while running and after completion) */}
          {(runningSupervisor || supervisorDetail) && (
            <SupervisorPipeline
              running={runningSupervisor}
              detail={supervisorDetail}
              onSelectTab={switchTab}
            />
          )}

          {/* Tab Panels */}
          {activeTab === 'overview' && (
            <div className="space-y-6">
              {loading && <SkeletonCard title="Market Overview" lines={4} />}

              {data && !loading && (
                <>
                  {stats && (
                    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                      <div className="nt-panel p-4">
                        <p className="text-xs text-[var(--color-muted)]">Latest close</p>
                        <p className="mt-1 nt-num text-xl font-semibold text-[var(--color-ink)]">
                          {cur}{stats.last.toFixed(2)}
                        </p>
                      </div>
                      <div className="nt-panel p-4">
                        <p className="text-xs text-[var(--color-muted)]">Change over period</p>
                        <p
                          className={`mt-1 nt-num text-xl font-semibold ${
                            stats.change >= 0 ? 'text-emerald-400' : 'text-red-400'
                          }`}
                        >
                          {stats.change >= 0 ? '+' : ''}
                          {stats.change.toFixed(2)}%
                        </p>
                      </div>
                      <div className="nt-panel p-4">
                        <p className="text-xs text-[var(--color-muted)]">Period high</p>
                        <p className="mt-1 nt-num text-xl font-semibold text-[var(--color-ink)]">
                          {cur}{stats.high.toFixed(2)}
                        </p>
                      </div>
                      <div className="nt-panel p-4">
                        <p className="text-xs text-[var(--color-muted)]">Period low</p>
                        <p className="mt-1 nt-num text-xl font-semibold text-[var(--color-ink)]">
                          {cur}{stats.low.toFixed(2)}
                        </p>
                      </div>
                    </div>
                  )}

                  <div className="nt-panel p-4">
                    <div ref={priceRef} />
                    <div ref={volumeRef} />
                  </div>

                  <div className="nt-panel p-4 text-sm text-[var(--color-ink-2)] space-y-1">
                    <p>
                      <span className="font-medium text-[var(--color-ink)]">Source: </span>
                      {data.source} | Retrieved {new Date(data.retrieved_at).toLocaleString()}
                    </p>
                    <p className="text-xs text-[var(--color-muted)]">
                      Validation: {data.validation.rows_received} rows received,{' '}
                      {data.validation.rows_returned} kept ({data.validation.duplicates_removed}{' '}
                      duplicates, {data.validation.missing_removed} missing,{' '}
                      {data.validation.inconsistent_removed} inconsistent removed)
                    </p>
                  </div>

                  <div className="nt-panel p-5 overflow-x-auto">
                    <h3 className="text-base font-semibold text-[var(--color-ink)] border-b border-[var(--color-rule)] pb-2 mb-3">
                      Latest Prices (OHLCV)
                    </h3>
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="border-b border-[var(--color-rule-2)] text-left text-xs text-[var(--color-muted)]">
                          <th className="py-1.5 pr-3">Date</th>
                          <th className="text-right pr-3">Open</th>
                          <th className="text-right pr-3">High</th>
                          <th className="text-right pr-3">Low</th>
                          <th className="text-right pr-3">Close</th>
                          <th className="text-right">Volume</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--color-rule)]">
                        {data.prices.slice(-10).reverse().map((r) => (
                          <tr key={r.date}>
                            <td className="py-2 pr-3 nt-num text-xs text-[var(--color-ink-2)]">
                              {r.date}
                            </td>
                            <td className="pr-3 nt-num text-right">{cur}{r.open}</td>
                            <td className="pr-3 nt-num text-right">{cur}{r.high}</td>
                            <td className="pr-3 nt-num text-right">{cur}{r.low}</td>
                            <td className="pr-3 nt-num text-right font-semibold text-[var(--color-ink)]">
                              {cur}{r.close}
                            </td>
                            <td className="nt-num text-right text-[var(--color-muted)]">
                              {r.volume.toLocaleString()}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              )}

              <CompanyInfo symbol={selected.symbol} market={selected.market} />
            </div>
          )}

          {activeTab === 'fundamental' && (
            <PanelErrorBoundary label="Fundamental Analysis">
              <FundamentalAnalysis symbol={selected.symbol} market={selected.market} />
            </PanelErrorBoundary>
          )}

          {activeTab === 'technical' && (
            <PanelErrorBoundary label="Technical Analysis">
              <TechnicalAnalysis symbol={selected.symbol} market={selected.market} period={period} />
            </PanelErrorBoundary>
          )}

          {activeTab === 'news' && (
            <PanelErrorBoundary label="News & Sentiment">
              <NewsAnalysis symbol={selected.symbol} market={selected.market} />
            </PanelErrorBoundary>
          )}

          {activeTab === 'risk' && (
            <PanelErrorBoundary label="Risk Analysis">
              <RiskAnalysis symbol={selected.symbol} market={selected.market} />
            </PanelErrorBoundary>
          )}

          {activeTab === 'compare' && (
            <PanelErrorBoundary label="Stock Comparison">
              <CompareStocks initialSymbol={selected.symbol} initialMarket={selected.market} />
            </PanelErrorBoundary>
          )}

          {activeTab === 'report' && (
            supervisorDetail ? (
              <ReportViewer taskId={supervisorDetail.task_id} ticker={selected.symbol} />
            ) : (
              <div className="nt-panel p-6 space-y-3">
                <h3 className="text-lg font-semibold text-[var(--color-ink)]">
                  Generate Consolidated Research Report
                </h3>
                <p className="text-sm text-[var(--color-muted)]">
                  Run the LangGraph Supervisor workflow to combine all 4 agents, customize report headings, and export Markdown or PDF.
                </p>
                <select
                  aria-label="Demo failure recovery mode"
                  value={simulateMode}
                  onChange={(e) => setSimulateMode(e.target.value)}
                  className="nt-input py-1.5 text-xs"
                >
                  <option value="none">Live run</option>
                  <option value="transient_news_retry">Demo: Retry (2/3)</option>
                  <option value="missing_news">Demo: Missing news</option>
                </select>
                <button
                  type="button"
                  onClick={runSupervisor}
                  disabled={runningSupervisor}
                  className="nt-btn nt-btn--primary"
                >
                  {runningSupervisor ? 'Running Supervisor...' : 'Run & Persist Full Research'}
                </button>
              </div>
            )
          )}

          {activeTab === 'sources' && <SourcesTab supervisorDetail={supervisorDetail} />}

          {/* Unified Limitations at the very end */}
          <section className="nt-panel p-5 space-y-2">
            <h3 className="text-base font-semibold text-[var(--color-ink)]">
              Limitations &amp; Disclaimers
            </h3>
            <ul className="list-disc pl-5 text-xs text-[var(--color-muted)] space-y-1">
              <li>
                Technical indicators describe historical price behaviour and are not guaranteed predictions.
              </li>
              <li>
                Moving averages lag price action and can give false signals in sideways markets.
              </li>
              <li>
                Market data and news come from Yahoo Finance and are not adjusted for dividends; automated sentiment and scenario ranges are not investment advice.
              </li>
            </ul>
          </section>
        </>
      )}
    </AppShell>
  )
}
