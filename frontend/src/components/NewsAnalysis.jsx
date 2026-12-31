import { useEffect, useState } from 'react'
import api, { getErrorMessage } from '../api'
import SkeletonCard from './ui/SkeletonCard'

const SENTIMENT_STYLE = {
  positive: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
  negative: 'bg-red-500/20 text-red-300 border-red-500/40',
  mixed: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
  neutral: 'bg-slate-700 text-slate-300 border-slate-600',
  unavailable: 'bg-slate-700 text-slate-400 border-slate-600',
}

export default function NewsAnalysis({ symbol, market }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError('')
    api
      .get(`/news/${encodeURIComponent(symbol)}`, { params: { market } })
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
    return () => {
      cancelled = true
    }
  }, [symbol, market])

  if (loading) return <SkeletonCard title="News & Sentiment" lines={4} />
  if (error) return <p className="mt-6 text-sm text-red-300">{error}</p>
  if (!data) return null

  return (
    <div className="mt-8 rounded-xl bg-slate-800 p-6 space-y-5 border border-slate-700">
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
        <div className="flex-1">
          <h3 className="text-lg font-semibold text-emerald-400">News &amp; Sentiment Agent</h3>
          <p className="mt-1 text-sm text-slate-300">{data.summary}</p>
        </div>
        <span
          className={`shrink-0 rounded-md border px-3 py-1 text-xs font-semibold capitalize ${
            SENTIMENT_STYLE[data.overall_sentiment] || SENTIMENT_STYLE.neutral
          }`}
        >
          Overall: {data.overall_sentiment}
        </span>
      </div>

      {/* Sentiment breakdown */}
      <div className="grid gap-3 sm:grid-cols-4">
        <div className="rounded-lg bg-slate-900 p-3">
          <p className="text-xs text-slate-500">Articles Analyzed</p>
          <p className="text-lg font-semibold">{data.article_count}</p>
        </div>
        <div className="rounded-lg bg-slate-900 p-3">
          <p className="text-xs text-slate-500">Positive</p>
          <p className="text-lg font-semibold text-emerald-400">{data.sentiment_counts?.positive ?? 0}</p>
        </div>
        <div className="rounded-lg bg-slate-900 p-3">
          <p className="text-xs text-slate-500">Negative</p>
          <p className="text-lg font-semibold text-red-400">{data.sentiment_counts?.negative ?? 0}</p>
        </div>
        <div className="rounded-lg bg-slate-900 p-3">
          <p className="text-xs text-slate-500">Neutral</p>
          <p className="text-lg font-semibold text-slate-300">{data.sentiment_counts?.neutral ?? 0}</p>
        </div>
      </div>

      {data.conflicting_reports && data.conflict_summary && (
        <div className="rounded-lg bg-amber-500/10 border border-amber-500/30 p-3 text-xs text-amber-200">
          <span className="font-semibold">Conflicting Reports: </span>
          {data.conflict_summary}
        </div>
      )}

      {data.event_highlights?.length > 0 && (
        <div className="space-y-3">
          <h4 className="text-sm font-semibold text-emerald-400">
            Corporate Events &amp; Investor Impact
          </h4>
          <div className="grid gap-3 sm:grid-cols-2">
            {data.event_highlights.map((ev, idx) => (
              <div
                key={`${ev.event_type}-${idx}`}
                className="rounded-lg bg-slate-900 border border-slate-700 p-3.5 space-y-2"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="rounded bg-emerald-500/15 border border-emerald-500/30 px-2 py-0.5 text-xs font-medium text-emerald-300 capitalize">
                    {ev.event_type.replace('_', ' ')}
                  </span>
                  <span className="text-xs text-slate-500">
                    {ev.source_name || 'Yahoo Finance'}
                    {ev.published_at ? ` · ${new Date(ev.published_at).toLocaleDateString()}` : ''}
                  </span>
                </div>
                {ev.source_url ? (
                  <a
                    href={ev.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="block text-sm font-medium text-slate-100 hover:text-emerald-400 underline decoration-slate-600"
                  >
                    {ev.headline}
                  </a>
                ) : (
                  <p className="text-sm font-medium text-slate-100">{ev.headline}</p>
                )}
                {ev.summary && <p className="text-xs text-slate-400 line-clamp-2">{ev.summary}</p>}
                <p className="text-xs text-amber-200/90 bg-amber-500/10 border border-amber-500/20 rounded p-2">
                  <span className="font-semibold">Why it matters to investors: </span>
                  {ev.investor_relevance}
                </p>
              </div>
            ))}
          </div>
        </div>
      )}

      {data.articles?.length > 0 && (
        <div className="space-y-2">
          <h4 className="text-sm font-semibold text-emerald-400">Recent Headlines &amp; Sources</h4>
          <ul className="space-y-2">
            {data.articles.slice(0, 8).map((art, idx) => (
              <li key={`${art.url || art.title}-${idx}`} className="rounded-lg bg-slate-900 p-3">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  {art.url ? (
                    <a
                      href={art.url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-sm font-medium text-slate-100 hover:text-emerald-400 underline decoration-slate-600"
                    >
                      {art.title}
                    </a>
                  ) : (
                    <span className="text-sm font-medium text-slate-100">{art.title}</span>
                  )}
                  <span
                    className={`shrink-0 rounded border px-2 py-0.5 text-xs capitalize ${
                      SENTIMENT_STYLE[art.sentiment] || SENTIMENT_STYLE.neutral
                    }`}
                  >
                    {art.sentiment}
                  </span>
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  {art.publisher || 'Yahoo Finance'}
                  {art.published_at ? ` | ${new Date(art.published_at).toLocaleString()}` : ''}
                  {art.event_type ? ` | Event: ${art.event_type.replace('_', ' ')}` : ''}
                </p>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
