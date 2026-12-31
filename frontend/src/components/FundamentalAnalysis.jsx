import { useEffect, useRef, useState } from 'react'
import Plotly from 'plotly.js-dist-min'
import api, { getErrorMessage } from '../api'
import ExplainableMetric from './MetricExplain'
import { currencySymbol } from '../utils/currency'
import SkeletonCard from './ui/SkeletonCard'

const compact = new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 2 })
const fmt = (v) => (v === null || v === undefined ? '—' : compact.format(v))
const pct = (v) => (v === null || v === undefined ? '—' : `${(v * 100).toFixed(1)}%`)
const num = (v) => (v === null || v === undefined ? '—' : Number(v).toFixed(2))

export default function FundamentalAnalysis({ symbol, market }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const peerChartRef = useRef(null)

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

  useEffect(() => {
    const el = peerChartRef.current
    if (!data?.peer_comparison?.length || !el) return

    const items = [
      {
        symbol: data.symbol || symbol,
        pe: data.valuation_ratios?.pe_ratio ?? null,
        pb: data.valuation_ratios?.pb_ratio ?? null,
      },
      ...data.peer_comparison.map((p) => ({
        symbol: p.symbol,
        pe: p.pe ?? null,
        pb: p.pb ?? null,
      })),
    ]

    const labels = items.map((x) => x.symbol)
    Plotly.newPlot(
      el,
      [
        {
          type: 'bar',
          name: 'P/E Ratio',
          x: labels,
          y: items.map((x) => x.pe),
          marker: { color: '#10b981' },
        },
        {
          type: 'bar',
          name: 'P/B Ratio',
          x: labels,
          y: items.map((x) => x.pb),
          marker: { color: '#38bdf8' },
        },
      ],
      {
        barmode: 'group',
        paper_bgcolor: 'rgba(0,0,0,0)',
        plot_bgcolor: 'rgba(0,0,0,0)',
        font: { color: '#cbd5e1', size: 11 },
        margin: { l: 42, r: 16, t: 28, b: 36 },
        height: 240,
        title: { text: 'Peer Valuation Comparison (P/E & P/B)', font: { size: 13 } },
        xaxis: { gridcolor: '#1e293b' },
        yaxis: { gridcolor: '#1e293b' },
        legend: { orientation: 'h', y: 1.15 },
      },
      { responsive: true, displaylogo: false },
    )

    return () => {
      Plotly.purge(el)
    }
  }, [data, symbol])

  if (loading) return <SkeletonCard title="Fundamental Analysis" lines={4} />
  if (error) return <p className="mt-6 text-sm text-red-300">{error}</p>
  if (!data) return null

  const { revenue_and_earnings: re, profitability: prof, debt_and_stability: debt, valuation_ratios: val, ml_outlook: ml } = data
  const cur = currencySymbol(market, symbol)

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

      {/* Metrics Grid with Formula Drawer */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          {
            label: 'Revenue Growth (YoY)',
            value: pct(re.revenue_growth),
            formula: '(Revenue_t - Revenue_{t-1}) / |Revenue_{t-1}|',
            inputs: `Latest Revenue: ${fmt(re.latest_revenue)}`,
          },
          {
            label: 'Earnings Growth (YoY)',
            value: pct(re.earnings_growth),
            formula: '(NetIncome_t - NetIncome_{t-1}) / |NetIncome_{t-1}|',
            inputs: `Latest Net Income: ${fmt(re.latest_net_income)}`,
          },
          {
            label: 'Gross Margin',
            value: pct(prof.gross_margin),
            formula: 'Gross Profit / Total Revenue',
            inputs: `Revenue: ${fmt(re.latest_revenue)}`,
          },
          {
            label: 'Net Margin',
            value: pct(prof.net_margin),
            formula: 'Net Income / Total Revenue',
            inputs: `Net Income: ${fmt(re.latest_net_income)}, Revenue: ${fmt(re.latest_revenue)}`,
          },
          {
            label: 'P/E Ratio',
            value: num(val.pe_ratio),
            formula: 'Share Price / Trailing 12M EPS (Yahoo Finance)',
            inputs: 'Provider-reported trailing P/E',
          },
          {
            label: 'P/B Ratio',
            value: num(val.pb_ratio),
            formula: 'Market Cap / Book Value of Equity (Yahoo Finance)',
            inputs: `Equity: ${fmt(debt.stockholders_equity)}`,
          },
          {
            label: 'ROE',
            value: pct(val.roe),
            formula: "Net Income / Stockholders' Equity",
            inputs: `Net Income: ${fmt(re.latest_net_income)}, Equity: ${fmt(debt.stockholders_equity)}`,
          },
          {
            label: 'Debt-to-Equity',
            value: num(debt.debt_to_equity),
            formula: "Total Debt / Stockholders' Equity",
            inputs: `Total Debt: ${fmt(debt.total_debt)}, Equity: ${fmt(debt.stockholders_equity)}`,
          },
        ].map((m) => (
          <ExplainableMetric
            key={m.label}
            label={m.label}
            value={m.value}
            formula={m.formula}
            inputs={m.inputs}
          />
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
                  <td>{h.revenue != null ? `${cur}${fmt(h.revenue)}` : '—'}</td>
                  <td>{h.net_income != null ? `${cur}${fmt(h.net_income)}` : '—'}</td>
                  <td>{pct(h.net_margin)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Peer Comparison */}
      {data.peer_comparison.length > 0 && (
        <div className="space-y-4">
          <h4 className="text-sm font-semibold text-emerald-400">Peer Comparison</h4>
          <div className="rounded-lg bg-slate-900 border border-slate-700 p-3">
            <div ref={peerChartRef} />
          </div>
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