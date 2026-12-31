import { useEffect, useState } from 'react'
import api, { getErrorMessage } from '../api'

function inferMarket(sym, fallback = 'NASDAQ') {
  const u = sym.trim().toUpperCase()
  if (u.endsWith('.NS')) return 'NSE'
  if (u.endsWith('.BO')) return 'BSE'
  return fallback
}

const fmtNum = (v, suffix = '') =>
  v === null || v === undefined || Number.isNaN(Number(v)) ? '—' : `${Number(v).toFixed(2)}${suffix}`

const fmtPct = (v) =>
  v === null || v === undefined || Number.isNaN(Number(v)) ? '—' : `${(Number(v) * 100).toFixed(1)}%`

async function fetchStockSnapshot(symbol, market) {
  const enc = encodeURIComponent(symbol)
  const [fRes, tRes, rRes] = await Promise.allSettled([
    api.get(`/fundamental/${enc}`, { params: { market } }),
    api.get(`/stocks/${enc}/technical`, { params: { market, period: '1Y' } }),
    api.get(`/risk/${enc}`, { params: { market } }),
  ])

  const f = fRes.status === 'fulfilled' ? fRes.value.data : null
  const t = tRes.status === 'fulfilled' ? tRes.value.data : null
  const r = rRes.status === 'fulfilled' ? rRes.value.data : null

  if (!f && !t && !r) {
    const firstErr = [fRes, tRes, rRes].find((x) => x.status === 'rejected')?.reason
    throw new Error(firstErr ? getErrorMessage(firstErr) : `No data found for ${symbol}`)
  }

  return {
    symbol: f?.symbol || t?.analysis?.symbol || r?.symbol || symbol,
    market,
    companyName: f?.company_name || symbol,
    pe: f?.valuation_ratios?.pe_ratio ?? null,
    pb: f?.valuation_ratios?.pb_ratio ?? null,
    roe: f?.valuation_ratios?.roe ?? null,
    debtToEquity: f?.debt_and_stability?.debt_to_equity ?? null,
    revenueGrowth: f?.revenue_and_earnings?.revenue_growth ?? null,
    netMargin: f?.profitability?.net_margin ?? null,
    trend: t?.analysis?.trend ?? '—',
    trendScore: t?.analysis?.score ?? null,
    volatility: r?.volatility_annualized_pct ?? t?.signals?.volatility?.annualized_pct ?? null,
    maxDrawdown: r?.drawdown?.max_drawdown_pct ?? null,
    riskLevel: r?.risk_level ?? '—',
    riskScore: r?.risk_score ?? null,
  }
}

export default function CompareStocks({ initialSymbol, initialMarket }) {
  const [tickerA, setTickerA] = useState(initialSymbol || 'AAPL')
  const [tickerB, setTickerB] = useState(
    initialSymbol?.endsWith('.NS') ? 'INFY.NS' : 'MSFT',
  )
  const [snapA, setSnapA] = useState(null)
  const [snapB, setSnapB] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (initialSymbol) {
      setTickerA(initialSymbol)
      if (initialSymbol.endsWith('.NS') && tickerB === 'MSFT') {
        setTickerB('INFY.NS')
      }
    }
  }, [initialSymbol])

  async function runCompare(e) {
    if (e) e.preventDefault()
    const a = tickerA.trim().toUpperCase()
    const b = tickerB.trim().toUpperCase()
    if (!a || !b) return
    setLoading(true)
    setError('')
    try {
      const [resA, resB] = await Promise.all([
        fetchStockSnapshot(a, inferMarket(a, initialMarket || 'NASDAQ')),
        fetchStockSnapshot(b, inferMarket(b, initialMarket || 'NASDAQ')),
      ])
      setSnapA(resA)
      setSnapB(resB)
    } catch (err) {
      setError(err.message || getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    runCompare()
  }, [])

  const rows =
    snapA && snapB
      ? [
          ['Company', snapA.companyName, snapB.companyName],
          ['P/E Ratio', fmtNum(snapA.pe), fmtNum(snapB.pe)],
          ['P/B Ratio', fmtNum(snapA.pb), fmtNum(snapB.pb)],
          ['ROE', fmtPct(snapA.roe), fmtPct(snapB.roe)],
          ['Debt-to-Equity', fmtNum(snapA.debtToEquity), fmtNum(snapB.debtToEquity)],
          ['Revenue Growth (YoY)', fmtPct(snapA.revenueGrowth), fmtPct(snapB.revenueGrowth)],
          ['Net Margin', fmtPct(snapA.netMargin), fmtPct(snapB.netMargin)],
          [
            'Trend Score',
            snapA.trendScore !== null ? `${snapA.trend} (${snapA.trendScore > 0 ? '+' : ''}${snapA.trendScore}/6)` : '—',
            snapB.trendScore !== null ? `${snapB.trend} (${snapB.trendScore > 0 ? '+' : ''}${snapB.trendScore}/6)` : '—',
          ],
          ['20-Day Volatility', fmtNum(snapA.volatility, '%'), fmtNum(snapB.volatility, '%')],
          ['Max Drawdown', fmtNum(snapA.maxDrawdown, '%'), fmtNum(snapB.maxDrawdown, '%')],
          [
            'Risk Score',
            snapA.riskScore !== null ? `${snapA.riskLevel.toUpperCase()} (${snapA.riskScore}/100)` : '—',
            snapB.riskScore !== null ? `${snapB.riskLevel.toUpperCase()} (${snapB.riskScore}/100)` : '—',
          ],
        ]
      : []

  return (
    <div className="nt-panel p-6 space-y-5">
      <div className="border-b border-[var(--color-rule)] pb-3">
        <h3 className="text-lg font-semibold text-[var(--color-ink)]">
          Side-by-Side Stock Comparison
        </h3>
        <p className="text-xs text-[var(--color-muted)] mt-0.5">
          Compare valuation, profitability, trend score, max drawdown, and risk score for any two tickers (e.g. TCS.NS vs INFY.NS or AAPL vs MSFT).
        </p>
      </div>

      <form onSubmit={runCompare} className="grid gap-3 sm:grid-cols-5 items-end">
        <div className="sm:col-span-2">
          <label className="block mb-1 text-xs text-[var(--color-muted)]">Stock A</label>
          <input
            value={tickerA}
            onChange={(e) => setTickerA(e.target.value)}
            placeholder="e.g. TCS.NS or AAPL"
            className="nt-input w-full nt-num"
          />
        </div>
        <div className="sm:col-span-2">
          <label className="block mb-1 text-xs text-[var(--color-muted)]">Stock B</label>
          <input
            value={tickerB}
            onChange={(e) => setTickerB(e.target.value)}
            placeholder="e.g. INFY.NS or MSFT"
            className="nt-input w-full nt-num"
          />
        </div>
        <button type="submit" disabled={loading} className="nt-btn nt-btn--primary w-full">
          {loading ? 'Comparing...' : 'Compare'}
        </button>
      </form>

      {error && (
        <p className="rounded-lg bg-red-500/10 border border-red-500/40 px-3 py-2 text-sm text-red-300">
          {error}
        </p>
      )}

      {loading && <p className="text-sm text-[var(--color-muted)]">Fetching live metrics for both stocks...</p>}

      {!loading && rows.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-[var(--color-rule-2)] text-left text-xs text-[var(--color-muted)]">
                <th className="py-2 pr-4 font-medium">Metric</th>
                <th className="py-2 pr-4 font-semibold text-emerald-400 nt-num">{snapA.symbol}</th>
                <th className="py-2 font-semibold text-sky-400 nt-num">{snapB.symbol}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--color-rule)]">
              {rows.map(([label, valA, valB]) => (
                <tr key={label}>
                  <td className="py-2.5 pr-4 text-[var(--color-ink-2)]">{label}</td>
                  <td className="py-2.5 pr-4 nt-num text-[var(--color-ink)]">{valA}</td>
                  <td className="py-2.5 nt-num text-[var(--color-ink)]">{valB}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
