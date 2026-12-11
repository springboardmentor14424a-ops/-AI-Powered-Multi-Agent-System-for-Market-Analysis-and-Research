import React, { useState } from 'react';
import {
  Newspaper,
  Megaphone,
  AlertTriangle,
  ExternalLink,
  Calendar,
  TrendingUp,
  TrendingDown,
  Minus,
  ShieldAlert,
  Sparkles,
  FileCheck2,
  Filter
} from 'lucide-react';

export default function NewsSentimentPanel({ data, isLoading }) {
  const [filterMode, setFilterMode] = useState('ALL'); // ALL | Positive | Negative | Neutral | Earnings | Acquisition | Regulatory

  if (isLoading) {
    return (
      <div className="glass-panel rounded-3xl p-8 bg-white border border-[#8DB9F0]/30 text-center text-xs text-slate-500 font-mono">
        Retrieving permitted financial news, official announcements, corporate events, and conflict checks...
      </div>
    );
  }

  if (!data) {
    return (
      <div className="glass-panel rounded-3xl p-8 bg-white border border-[#8DB9F0]/30 text-center text-xs text-slate-500">
        No news & sentiment analysis data available for this ticker.
      </div>
    );
  }

  const breakdown = data.sentiment_breakdown || { positive: 0, negative: 0, neutral: 0 };
  const eventCounts = data.event_counts || {};
  const keyEvents = data.key_events || [];
  const officialAnnouncements = data.official_announcements || [];
  const newsArticles = data.news_articles || [];
  const conflicts = data.conflicts_and_uncertainties || [];

  const allItems = [...officialAnnouncements, ...newsArticles];
  const filteredItems = allItems.filter((item) => {
    if (filterMode === 'ALL') return true;
    if (['Positive', 'Negative', 'Neutral'].includes(filterMode)) {
      return item.sentiment === filterMode;
    }
    if (filterMode === 'Earnings') {
      return (item.event_categories || []).includes('Earnings Announcement');
    }
    if (filterMode === 'Acquisition') {
      return (item.event_categories || []).includes('Acquisition / M&A');
    }
    if (filterMode === 'Regulatory') {
      return (item.event_categories || []).includes('Regulatory Development');
    }
    return true;
  });

  const sentimentStyle = (sent) => {
    if (sent === 'Positive') {
      return 'bg-emerald-50 text-emerald-700 border-emerald-200';
    }
    if (sent === 'Negative') {
      return 'bg-rose-50 text-rose-700 border-rose-200';
    }
    return 'bg-slate-100 text-slate-700 border-slate-200';
  };

  const SentimentIcon = ({ sent }) => {
    if (sent === 'Positive') return <TrendingUp className="w-3.5 h-3.5 text-emerald-600" />;
    if (sent === 'Negative') return <TrendingDown className="w-3.5 h-3.5 text-rose-600" />;
    return <Minus className="w-3.5 h-3.5 text-slate-500" />;
  };

  const bannerColors =
    data.overall_sentiment === 'Positive'
      ? 'from-emerald-50/90 via-white to-[#f0f6fd] border-emerald-200'
      : data.overall_sentiment === 'Negative'
      ? 'from-rose-50/90 via-white to-[#fdeee8] border-rose-200'
      : 'from-[#f4f3fb] via-white to-[#f0f6fd] border-[#d7d4f2]';

  return (
    <div className="space-y-6">
      {/* Executive Sentiment Banner */}
      <div className={`glass-panel rounded-3xl p-6 bg-gradient-to-r ${bannerColors} border shadow-md`}>
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-slate-200/70">
          <div>
            <div className="flex flex-wrap items-center gap-2 text-xs font-mono font-bold text-[#9b5136] mb-1.5">
              <Newspaper className="w-4 h-4 text-[#be6543]" />
              <span>Module 5: News & Sentiment Analysis Agent</span>
              <span className={`px-2.5 py-0.5 rounded-full text-[11px] border ${sentimentStyle(data.overall_sentiment)}`}>
                {data.overall_sentiment} ({data.sentiment_score_display || `${data.sentiment_score}/100`})
              </span>
            </div>
            <h3 className="text-lg font-extrabold text-slate-900">
              {data.company_name} ({data.ticker} · {data.market}) — News, Announcements & Event Intelligence
            </h3>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs font-mono">
            <span className="px-3 py-1.5 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 font-bold">
              +{breakdown.positive} Positive
            </span>
            <span className="px-3 py-1.5 rounded-xl bg-slate-100 border border-slate-200 text-slate-700 font-bold">
              {breakdown.neutral} Neutral
            </span>
            <span className="px-3 py-1.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 font-bold">
              -{breakdown.negative} Negative
            </span>
          </div>
        </div>

        <p className="text-xs sm:text-sm text-slate-700 leading-relaxed pt-3">{data.summary}</p>

        <div className="mt-3 pt-3 border-t border-slate-200/60 flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-slate-500">
          <span>Feed: <strong className="text-slate-700">{data.data_source}</strong></span>
          <span>Retrieved: {data.retrieval_timestamp}</span>
        </div>
      </div>

      {/* Corporate Event Counters */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="p-4 rounded-2xl bg-white border border-slate-200 shadow-xs">
          <span className="text-[10px] font-mono font-bold text-slate-400 uppercase">Earnings Announcements</span>
          <p className="text-xl font-extrabold text-slate-900 font-mono mt-1">
            {eventCounts.earnings_announcements ?? 0}
          </p>
        </div>
        <div className="p-4 rounded-2xl bg-white border border-slate-200 shadow-xs">
          <span className="text-[10px] font-mono font-bold text-slate-400 uppercase">Acquisitions / M&A</span>
          <p className="text-xl font-extrabold text-indigo-700 font-mono mt-1">
            {eventCounts.acquisitions ?? 0}
          </p>
        </div>
        <div className="p-4 rounded-2xl bg-white border border-slate-200 shadow-xs">
          <span className="text-[10px] font-mono font-bold text-slate-400 uppercase">Regulatory Developments</span>
          <p className="text-xl font-extrabold text-amber-700 font-mono mt-1">
            {eventCounts.regulatory_developments ?? 0}
          </p>
        </div>
        <div className="p-4 rounded-2xl bg-white border border-slate-200 shadow-xs">
          <span className="text-[10px] font-mono font-bold text-slate-400 uppercase">Official Announcements</span>
          <p className="text-xl font-extrabold text-emerald-700 font-mono mt-1">
            {eventCounts.official_announcements ?? 0}
          </p>
        </div>
      </div>

      {/* Conflicting Reports & Uncertain Information Alert Box */}
      {conflicts.length > 0 && (
        <div className="rounded-3xl p-5 bg-gradient-to-r from-amber-50 via-[#fff9f2] to-rose-50/70 border border-amber-200 shadow-sm space-y-3">
          <div className="flex items-center space-x-2 text-xs font-extrabold uppercase tracking-wider text-amber-900">
            <ShieldAlert className="w-4 h-4 text-amber-700" />
            <span>Conflicting Reports & Uncertain Information ({conflicts.length})</span>
          </div>
          <div className="space-y-2">
            {conflicts.map((c, idx) => (
              <div
                key={idx}
                className="p-3 rounded-2xl bg-white/90 border border-amber-200/80 flex flex-col sm:flex-row sm:items-start justify-between gap-2 text-xs"
              >
                <div className="flex items-start space-x-2">
                  <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                  <div>
                    <p className="font-bold text-slate-900">
                      {c.type}
                      <span className="ml-2 text-[10px] font-mono px-2 py-0.5 rounded-full bg-amber-100 text-amber-800">
                        {c.severity} Priority
                      </span>
                    </p>
                    <p className="text-slate-600 mt-0.5 leading-relaxed">{c.description}</p>
                  </div>
                </div>
                {c.sources_involved?.length > 0 && (
                  <span className="text-[10px] font-mono text-slate-500 shrink-0">
                    Sources: {c.sources_involved.join(' vs ')}
                  </span>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Key Corporate Events & Why They Matter to Investors */}
      {keyEvents.length > 0 && (
        <div className="glass-panel rounded-3xl p-6 bg-white border border-slate-200 shadow-sm space-y-4">
          <div className="flex items-center space-x-2">
            <Sparkles className="w-4 h-4 text-[#be6543]" />
            <h4 className="text-sm font-extrabold text-slate-900">
              Key Corporate Events & Investor Impact
            </h4>
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            {keyEvents.map((ev, idx) => (
              <div
                key={idx}
                className="p-4 rounded-2xl bg-slate-50/80 border border-slate-200 flex flex-col justify-between space-y-3"
              >
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] font-mono font-bold px-2.5 py-0.5 rounded-full bg-[#E9E8F8] text-[#524398]">
                      {ev.category}
                    </span>
                    <span className={`inline-flex items-center space-x-1 text-[10px] font-mono font-bold px-2 py-0.5 rounded-full border ${sentimentStyle(ev.sentiment)}`}>
                      <SentimentIcon sent={ev.sentiment} />
                      <span>{ev.sentiment}</span>
                    </span>
                  </div>
                  <h5 className="text-xs font-extrabold text-slate-900 leading-snug">{ev.headline}</h5>
                  <p className="text-[11px] text-slate-600 leading-relaxed">{ev.summary}</p>
                  <div className="p-2.5 rounded-xl bg-white border border-slate-200/80">
                    <p className="text-[10px] font-mono font-bold uppercase text-[#3575cb] mb-0.5">
                      Why This Matters to Investors
                    </p>
                    <p className="text-[11px] text-slate-700 leading-relaxed">
                      {ev.why_it_matters_to_investors}
                    </p>
                  </div>
                </div>
                <div className="pt-2 border-t border-slate-200/70 flex items-center justify-between text-[10px] font-mono text-slate-500">
                  <span>{ev.source_name} · {ev.published_display}</span>
                  {ev.url && (
                    <a
                      href={ev.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center space-x-1 text-[#3575cb] hover:underline font-bold"
                    >
                      <span>Source</span>
                      <ExternalLink className="w-3 h-3" />
                    </a>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Filterable Official Announcements & Financial News Feed */}
      <div className="glass-panel rounded-3xl p-6 bg-white border border-slate-200 shadow-sm space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-slate-100">
          <div className="flex items-center space-x-2">
            <Megaphone className="w-4 h-4 text-[#3575cb]" />
            <h4 className="text-sm font-extrabold text-slate-900">
              Official Company Announcements & Financial News ({filteredItems.length})
            </h4>
          </div>

          <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-mono">
            <Filter className="w-3.5 h-3.5 text-slate-400 mr-1" />
            {['ALL', 'Positive', 'Negative', 'Neutral', 'Earnings', 'Acquisition', 'Regulatory'].map((mode) => (
              <button
                key={mode}
                onClick={() => setFilterMode(mode)}
                className={`px-2.5 py-1 rounded-lg border transition-all ${
                  filterMode === mode
                    ? 'bg-slate-900 text-white border-slate-900 font-bold'
                    : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'
                }`}
              >
                {mode}
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-3">
          {filteredItems.length === 0 ? (
            <p className="text-xs text-slate-500 text-center py-6">
              No news or announcements match the '{filterMode}' filter.
            </p>
          ) : (
            filteredItems.map((item) => (
              <div
                key={item.id}
                className="p-4 rounded-2xl bg-slate-50/70 border border-slate-200/80 hover:border-[#8DB9F0] transition-all space-y-2"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    {item.is_official_announcement && (
                      <span className="inline-flex items-center space-x-1 px-2 py-0.5 rounded-full text-[10px] font-mono font-bold bg-indigo-100 text-indigo-800 border border-indigo-200">
                        <FileCheck2 className="w-3 h-3" />
                        <span>Official Announcement</span>
                      </span>
                    )}
                    {(item.event_categories || []).map((cat) => (
                      <span
                        key={cat}
                        className="px-2 py-0.5 rounded-full text-[10px] font-mono font-semibold bg-white border border-slate-200 text-slate-700"
                      >
                        {cat}
                      </span>
                    ))}
                    {item.is_uncertain && (
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-mono font-bold bg-amber-100 text-amber-800 border border-amber-200">
                        Uncertain / Unconfirmed
                      </span>
                    )}
                  </div>

                  <span className={`inline-flex items-center space-x-1 px-2.5 py-0.5 rounded-full text-[11px] font-mono font-bold border ${sentimentStyle(item.sentiment)}`}>
                    <SentimentIcon sent={item.sentiment} />
                    <span>{item.sentiment}</span>
                  </span>
                </div>

                <h5 className="text-xs sm:text-sm font-extrabold text-slate-900">{item.title}</h5>
                <p className="text-xs text-slate-600 leading-relaxed">{item.summary}</p>
                <p className="text-[11px] text-slate-600 bg-white/90 px-3 py-2 rounded-xl border border-slate-200/70">
                  <strong className="text-[#3575cb]">Investor Relevance:</strong> {item.why_it_matters_to_investors}
                </p>

                <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-[11px] font-mono text-slate-500">
                  <div className="flex items-center space-x-3">
                    <span className="font-bold text-slate-700">{item.source_name}</span>
                    <span className="flex items-center space-x-1">
                      <Calendar className="w-3 h-3" />
                      <span>{item.published_display}</span>
                    </span>
                  </div>
                  {item.url ? (
                    <a
                      href={item.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center space-x-1 text-[#3575cb] hover:underline font-bold"
                    >
                      <span>View Original Source</span>
                      <ExternalLink className="w-3.5 h-3.5" />
                    </a>
                  ) : (
                    <span className="text-amber-700">Source URL Missing</span>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
