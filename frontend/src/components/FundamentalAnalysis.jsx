import { useEffect, useState } from 'react'
import api, { getErrorMessage } from '../api'

const compact = new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 2 })
const fmt = (v) => (v === null || v === undefined ? '—' : compact.format(v))
const pct = (v) => (v === null || v === undefined ? '—' : `${(v * 100).toFixed(1)}%`)
const num = (v) => (v === null || v === undefined ? '—' : Number(v).toFixed(2))

export default function FundamentalAnalysis({ symbol, market }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError('')
    api
      .get(`/fundamental/${encodeURIComponent(symbol)}`, { params: { market } })
      .then((res) => { if (!cancelled) setData(res.data) })
      .catch((err) => { if (!cancelled) setError(getErrorMessage(err)) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [symbol, market])

  if (loading) return <p className="mt-6 text-slate-500">Running Fundamental Analysis Agent...</p>
  if (error) return <p className="mt-6 text-sm text-red-300">{error}</p>
  if (!data) return null

  const { revenue_and_earnings: re, profitability: prof, debt_and_stability: debt, valuation_ratios: val, ml_outlook: ml } = data

  return (
    <div className="mt-8 rounded-xl bg-slate-800 p-6 space-y-6 border border-emerald-500/30">
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
       <div className="flex-1">
        <h3 className="text-lg font-semibold text-emerald-400">Fundamental Analysis Agent</h3>
        <p className="mt-1 text-sm text-slate-300">{data.summary}</p>
      </div>
      {ml.available && (
        <div className="shrink-0 rounded-lg bg-slate-900 px-4 py-2 border border-emerald-500/40 sm:text-right">
          <p className="text-xs text-slate-400">ML Outlook ({ml.model_name})</p>
          <p className="text-sm font-bold text-emerald-400">{ml.prediction}</p>
          {ml.growth_probability !== null && (
            <p className="text-xs text-slate-400">Confidence: {(ml.growth_probability * 100).toFixed(1)}%</p>
          )}
        </div>
      )}
    </div>

      {/* Metrics Grid */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          ['Revenue Growth (YoY)', pct(re.revenue_growth)],
          ['Earnings Growth (YoY)', pct(re.earnings_growth)],
          ['Gross Margin', pct(prof.gross_margin)],
          ['Net Margin', pct(prof.net_margin)],
          ['P/E Ratio', num(val.pe_ratio)],
          ['P/B Ratio', num(val.pb_ratio)],
          ['ROE', pct(val.roe)],
          ['Debt-to-Equity', num(debt.debt_to_equity)],
        ].map(([label, value]) => (
          <div key={label} className="rounded-lg bg-slate-900 p-3">
            <p className="text-xs text-slate-500">{label}</p>
            <p className="text-lg font-semibold">{value}</p>
          </div>
        ))}
      </div>

      {/* Historical Performance */}
      {data.historical_performance.length > 0 && (
        <div>
          <h4 className="text-sm font-semibold text-emerald-400 mb-2">Historical Performance</h4>
          <table className="w-full text-sm">
            <thead className="text-left text-slate-500">
              <tr><th className="py-1">Period</th><th>Revenue</th><th>Net Income</th><th>Net Margin</th></tr>
            </thead>
            <tbody>
              {data.historical_performance.map((h) => (
                <tr key={h.period} className="border-t border-slate-700">
                  <td className="py-1">{h.period}</td>
                  <td>{fmt(h.revenue)}</td>
                  <td>{fmt(h.net_income)}</td>
                  <td>{pct(h.net_margin)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Peer Comparison */}
      {data.peer_comparison.length > 0 && (
        <div>
          <h4 className="text-sm font-semibold text-emerald-400 mb-2">Peer Comparison</h4>
          <table className="w-full text-sm">
            <thead className="text-left text-slate-500">
              <tr><th className="py-1">Peer</th><th>Market Cap</th><th>P/E</th><th>P/B</th><th>ROE</th></tr>
            </thead>
            <tbody>
              {data.peer_comparison.map((peer) => (
                <tr key={peer.symbol} className="border-t border-slate-700">
                  <td className="py-1 font-semibold">{peer.symbol}</td>
                  <td>{fmt(peer.market_cap)}</td>
                  <td>{num(peer.pe)}</td>
                  <td>{num(peer.pb)}</td>
                  <td>{pct(peer.roe)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Missing / Inconsistent Data Flags */}
      {data.data_quality_flags.length > 0 && (
        <div className="rounded-lg bg-amber-500/10 border border-amber-500/30 p-3 text-xs text-amber-200 space-y-1">
          <p className="font-semibold">Data Quality & Missing Information Flags:</p>
          {data.data_quality_flags.map((flag, i) => <p key={i}>• {flag}</p>)}
        </div>
      )}
    </div>
  )
}