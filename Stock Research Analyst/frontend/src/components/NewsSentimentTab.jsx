import React, { useState, useEffect, useCallback, useRef, useMemo } from 'react';
import {
  Search, Loader2, Newspaper, TrendingUp, TrendingDown, Minus,
  AlertTriangle, ShieldAlert, ShieldCheck, ExternalLink, Calendar,
  Building2, Scale, DollarSign, GitMerge, Sparkles, Filter,
  Info, CheckCircle2, Globe
} from 'lucide-react';
import api from '../api/axios';

const resolveMarket = (tkr, mkt) => {
  const valid = ['NSE', 'BSE', 'NASDAQ', 'NYSE'];
  const upperMkt = (mkt || '').toUpperCase();
  if (valid.includes(upperMkt)) return upperMkt;
  const upperTkr = (tkr || '').toUpperCase();
  if (upperTkr.endsWith('.NS')) return 'NSE';
  if (upperTkr.endsWith('.BO')) return 'BSE';
  return 'NASDAQ';
};

const sentimentMeta = (label) => {
  const low = (label || 'neutral').toLowerCase();
  if (low === 'positive') {
    return {
      text: 'Positive',
      cls: 'bg-emerald-900/50 text-emerald-300 border border-emerald-700/60',
      bar: 'bg-emerald-500',
      icon: TrendingUp,
      textColor: 'text-emerald-400',
    };
  }
  if (low === 'negative') {
    return {
      text: 'Negative',
      cls: 'bg-red-900/50 text-red-300 border border-red-700/60',
      bar: 'bg-red-500',
      icon: TrendingDown,
      textColor: 'text-red-400',
    };
  }
  return {
    text: 'Neutral',
    cls: 'bg-slate-800/80 text-slate-300 border border-slate-600/60',
    bar: 'bg-slate-400',
    icon: Minus,
    textColor: 'text-slate-300',
  };
};

const eventBadgeStyle = (eventKeys = []) => {
  if (eventKeys.includes('acquisition')) return 'bg-purple-900/50 text-purple-300 border border-purple-700/50';
  if (eventKeys.includes('earnings')) return 'bg-cyan-900/50 text-cyan-300 border border-cyan-700/50';
  if (eventKeys.includes('regulatory')) return 'bg-orange-900/50 text-orange-300 border border-orange-700/50';
  if (eventKeys.includes('capital_action')) return 'bg-emerald-900/40 text-emerald-300 border border-emerald-700/40';
  return 'bg-gray-800/80 text-gray-300 border border-gray-700';
};

const eventIcon = (key) => {
  if (key === 'acquisition') return GitMerge;
  if (key === 'earnings') return DollarSign;
  if (key === 'regulatory') return Scale;
  if (key === 'capital_action') return TrendingUp;
  return Building2;
};

function Card({ title, icon: Icon, children, iconColor = 'text-emerald-400', badge = null }) {
  return (
    <div className="bg-gray-900/60 border border-emerald-900/30 rounded-xl p-5">
      <div className="flex items-center justify-between gap-2 mb-4 flex-wrap">
        <h3 className="text-sm font-semibold text-gray-300 uppercase tracking-wider flex items-center gap-2">
          <Icon className={`w-4 h-4 ${iconColor}`} />
          {title}
        </h3>
        {badge}
      </div>
      {children}
    </div>
  );
}

export default function NewsSentimentTab({ initialStock = null }) {
  const [ticker, setTicker] = useState(initialStock?.ticker || 'AAPL');
  const [market, setMarket] = useState(
    initialStock ? resolveMarket(initialStock.ticker, initialStock.market) : 'NASDAQ'
  );
  const [companyHint, setCompanyHint] = useState(initialStock?.company_name || '');

  const [searchResults, setSearchResults] = useState([]);
  const [showDropdown, setShowDropdown] = useState(false);
  const debounceRef = useRef(null);

  const [loading, setLoading] = useState(false);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const activeReqRef = useRef(0);

  // Filters for articles feed
  const [sentimentFilter, setSentimentFilter] = useState('all'); // all | positive | neutral | negative
  const [categoryFilter, setCategoryFilter] = useState('all'); // all | official | earnings | acquisition | regulatory | uncertain
  const [headlineQuery, setHeadlineQuery] = useState('');

  const runAnalysis = useCallback(async (targetTicker, targetMarket, targetCompanyName = '') => {
    const clean = (targetTicker || '').trim().toUpperCase();
    if (!clean) return;
    const reqId = ++activeReqRef.current;
    setLoading(true);
    setError(null);
    setShowDropdown(false);

    try {
      const res = await api.get(`/agent/news/${encodeURIComponent(clean)}`, {
        params: {
          market: targetMarket || undefined,
          company_name: targetCompanyName || undefined,
        },
      });
      if (reqId === activeReqRef.current) {
        setData(res.data);
        setSentimentFilter('all');
        setCategoryFilter('all');
        setHeadlineQuery('');
      }
    } catch (err) {
      if (reqId === activeReqRef.current) {
        setData(null);
        setError(err.response?.data?.detail || 'Failed to analyze news and sentiment. Check the ticker and retry.');
      }
    } finally {
      if (reqId === activeReqRef.current) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    if (initialStock?.ticker) {
      const mkt = resolveMarket(initialStock.ticker, initialStock.market);
      setTicker(initialStock.ticker);
      setMarket(mkt);
      setCompanyHint(initialStock.company_name || '');
      runAnalysis(initialStock.ticker, mkt, initialStock.company_name || '');
    }
  }, [initialStock?.ticker, initialStock?.market, initialStock?.company_name, initialStock?.requestKey, runAnalysis]);

  const handleTickerChange = (val) => {
    setTicker(val);
    setCompanyHint('');
    if (debounceRef.current) clearTimeout(debounceRef.current);
    const trimmed = val.trim();
    if (trimmed.length < 2) {
      setSearchResults([]);
      setShowDropdown(false);
      return;
    }
    debounceRef.current = setTimeout(async () => {
      try {
        const res = await api.get('/stocks/search', { params: { q: trimmed, market: market || 'ALL' } });
        setSearchResults(res.data || []);
        setShowDropdown((res.data || []).length > 0);
      } catch {
        setSearchResults([]);
      }
    }, 350);
  };

  const handleSelectSuggestion = (s) => {
    const resolvedMkt = resolveMarket(s.ticker, s.market);
    setTicker(s.ticker);
    setMarket(resolvedMkt);
    setCompanyHint(s.company_name || '');
    setShowDropdown(false);
    runAnalysis(s.ticker, resolvedMkt, s.company_name || '');
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    runAnalysis(ticker, market, companyHint);
  };

  const filteredArticles = useMemo(() => {
    const list = data?.articles || [];
    const q = headlineQuery.trim().toLowerCase();
    return list.filter((art) => {
      if (sentimentFilter !== 'all' && art.sentiment !== sentimentFilter) return false;
      if (categoryFilter === 'official' && !art.is_official_announcement) return false;
      if (categoryFilter === 'uncertain' && !art.is_uncertain) return false;
      if (
        ['earnings', 'acquisition', 'regulatory'].includes(categoryFilter) &&
        !(art.event_keys || []).includes(categoryFilter)
      ) {
        return false;
      }
      if (q) {
        const hay = `${art.title} ${art.summary} ${art.source} ${art.primary_event}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [data?.articles, sentimentFilter, categoryFilter, headlineQuery]);

  const overall = data?.overall_sentiment || {};
  const counts = overall.counts || { positive: 0, neutral: 0, negative: 0 };
  const pcts = overall.percentages || { positive: 0, neutral: 0, negative: 0 };
  const eventCounts = data?.event_counts || {};
  const conflicts = data?.conflicting_reports || {};
  const uncertain = data?.uncertain_information || {};

  const overallMeta = sentimentMeta(overall.label);
  const OverallIcon = overallMeta.icon;

  return (
    <div className="space-y-6">
      {/* Header & Controls */}
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-semibold text-white flex items-center gap-2">
              <Newspaper className="w-5 h-5 text-emerald-400" />
              News &amp; Sentiment Analysis Agent
            </h2>
          </div>
        </div>

        {/* Search Bar */}
        <form onSubmit={handleSubmit} className="flex gap-3 flex-wrap relative">
          <div className="relative flex-1 min-w-[230px]">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-500" />
            <input
              value={ticker}
              onChange={(e) => handleTickerChange(e.target.value)}
              onFocus={() => searchResults.length > 0 && setShowDropdown(true)}
              placeholder="Enter ticker or company name (e.g. AAPL, NVDA, RELIANCE.NS, TCS.NS)..."
              className="w-full bg-gray-800/80 border border-gray-700 focus:border-emerald-500 rounded-xl pl-9 pr-4 py-2.5 text-sm text-white placeholder-gray-500 outline-none"
            />
            {showDropdown && searchResults.length > 0 && (
              <div className="absolute z-30 left-0 right-0 mt-1.5 bg-gray-900 border border-emerald-800/60 rounded-xl shadow-2xl max-h-60 overflow-y-auto">
                {searchResults.slice(0, 7).map((s) => (
                  <button
                    key={`${s.ticker}-${s.market}`}
                    type="button"
                    onClick={() => handleSelectSuggestion(s)}
                    className="w-full text-left px-4 py-2.5 hover:bg-emerald-900/30 flex items-center justify-between text-xs border-b border-gray-800/70 last:border-b-0"
                  >
                    <div>
                      <span className="font-mono font-bold text-emerald-400 mr-2">{s.ticker}</span>
                      <span className="text-gray-200">{s.company_name}</span>
                    </div>
                    <span className="text-gray-400 text-[11px] bg-gray-800 px-2 py-0.5 rounded">
                      {s.market || s.exchange}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>

          <select
            value={market}
            onChange={(e) => setMarket(e.target.value)}
            className="bg-gray-800/80 border border-gray-700 focus:border-emerald-500 rounded-xl px-3.5 py-2.5 text-sm text-white outline-none"
          >
            <option value="NASDAQ">NASDAQ</option>
            <option value="NYSE">NYSE</option>
            <option value="NSE">NSE</option>
            <option value="BSE">BSE</option>
            <option value="ALL">ALL</option>
          </select>

          <button
            type="submit"
            disabled={loading}
            className="bg-emerald-600 hover:bg-emerald-500 disabled:opacity-60 text-white text-sm font-semibold px-5 py-2.5 rounded-xl flex items-center gap-2 transition-colors shadow-lg shadow-emerald-900/30"
          >
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
            Analyze News &amp; Sentiment
          </button>
        </form>

        {/* Quick Picks */}
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="text-gray-500">Quick Select:</span>
          {[
            { t: 'AAPL', m: 'NASDAQ', n: 'Apple Inc.' },
            { t: 'MSFT', m: 'NASDAQ', n: 'Microsoft Corporation' },
            { t: 'NVDA', m: 'NASDAQ', n: 'NVIDIA Corporation' },
            { t: 'RELIANCE.NS', m: 'NSE', n: 'Reliance Industries Limited' },
            { t: 'TCS.NS', m: 'NSE', n: 'Tata Consultancy Services Limited' },
            { t: 'INFY.NS', m: 'NSE', n: 'Infosys Limited' },
          ].map((item) => (
            <button
              key={item.t}
              type="button"
              onClick={() => {
                setTicker(item.t);
                setMarket(item.m);
                setCompanyHint(item.n);
                runAnalysis(item.t, item.m, item.n);
              }}
              className="px-2.5 py-1 rounded-lg bg-gray-800/80 hover:bg-emerald-900/40 text-gray-300 hover:text-emerald-300 border border-gray-700/80 transition-colors font-mono"
            >
              {item.t}
            </button>
          ))}
        </div>
      </div>

      {/* Empty Prompt State */}
      {!loading && !data && !error && (
        <div className="bg-gray-900/40 border border-dashed border-emerald-900/40 rounded-2xl p-10 text-center space-y-3">
          <Newspaper className="w-10 h-10 text-emerald-500/70 mx-auto" />
          <h3 className="text-white font-semibold">Run Live News &amp; Sentiment Analysis</h3>
          <p className="text-gray-400 text-sm max-w-xl mx-auto">
            Select or search any stock above to retrieve live financial news and official corporate announcements, classify sentiment with the top FinancialPhraseBank ML model, summarize M&amp;A / earnings / regulatory catalysts, and detect conflicting or unconfirmed reports.
          </p>
        </div>
      )}

      {/* Error */}
      {error && (
        <div className="bg-red-950/50 border border-red-800/60 rounded-xl p-4 flex items-center gap-3 text-red-300 text-sm">
          <AlertTriangle className="w-5 h-5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Loading */}
      {loading && (
        <div className="py-16 flex flex-col items-center justify-center gap-3 text-gray-400">
          <Loader2 className="w-8 h-8 animate-spin text-emerald-400" />
          <p className="text-sm">
            Fetching permitted financial news &amp; official announcements for <span className="text-emerald-300 font-mono">{ticker.toUpperCase()}</span> and scoring sentiment...
          </p>
        </div>
      )}

      {/* Analysis Results */}
      {!loading && data && (
        <div className="space-y-6">
          {/* Company & ML Model Banner */}
          <div className="bg-gray-900/70 border border-emerald-800/40 rounded-xl p-5 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex items-center gap-2.5 flex-wrap">
                  <h3 className="text-xl font-bold text-white">{data.company_name}</h3>
                  <span className="font-mono text-xs bg-emerald-900/60 text-emerald-300 px-2.5 py-0.5 rounded-full border border-emerald-700/50">
                    {data.ticker}
                  </span>
                  <span className="text-xs bg-gray-800 text-gray-300 px-2.5 py-0.5 rounded-full">
                    {data.market}
                  </span>
                  {data.sector && (
                    <span className="text-xs bg-gray-800/70 text-gray-400 px-2.5 py-0.5 rounded-full">
                      {data.sector}
                    </span>
                  )}
                </div>
                <div className="flex flex-wrap items-center gap-2 mt-2 text-xs text-gray-400">
                  <span className="flex items-center gap-1">
                    <Globe className="w-3.5 h-3.5 text-emerald-400" />
                    Permitted Sources:
                  </span>
                  {(data.sources_queried || []).map((src) => (
                    <span key={src} className="bg-gray-800/90 text-gray-300 px-2 py-0.5 rounded border border-gray-700/80">
                      {src}
                    </span>
                  ))}
                  <span className="text-gray-500">
                    • {data.total_articles} items analyzed
                  </span>
                </div>
              </div>

              {/* Overall Verdict Pill */}
              <div className="flex items-center gap-3">
                <div className={`px-4 py-2 rounded-xl flex items-center gap-2.5 ${overallMeta.cls}`}>
                  <OverallIcon className="w-5 h-5" />
                  <div>
                    <div className="text-[10px] uppercase tracking-wider opacity-80">Overall News Sentiment</div>
                    <div className="text-base font-bold leading-tight">
                      {overall.label} ({overall.score >= 0 ? `+${overall.score}` : overall.score})
                    </div>
                  </div>
                </div>
              </div>
            </div>

            {/* Executive Summary */}
            <div className="bg-gray-950/70 border border-emerald-900/40 rounded-lg p-3.5 text-sm text-gray-200 leading-relaxed flex items-start gap-2.5">
              <Info className="w-4 h-4 text-emerald-400 mt-0.5 shrink-0" />
              <span>{data.executive_summary}</span>
            </div>
          </div>

          {/* KPI Strip: Sentiment Distribution + Event Detection Counts */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            {/* Sentiment Distribution */}
            <div className="lg:col-span-5 bg-gray-900/60 border border-emerald-900/30 rounded-xl p-4 space-y-3">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-gray-300 uppercase tracking-wider">Sentiment Classification Split</span>
                <span className="text-gray-400">Avg Confidence: <strong className="text-white">{overall.confidence_pct || 0}%</strong></span>
              </div>
              <div className="w-full h-3 bg-gray-800 rounded-full overflow-hidden flex">
                <div style={{ width: `${pcts.positive}%` }} className="bg-emerald-500 transition-all" title={`Positive: ${pcts.positive}%`} />
                <div style={{ width: `${pcts.neutral}%` }} className="bg-slate-400 transition-all" title={`Neutral: ${pcts.neutral}%`} />
                <div style={{ width: `${pcts.negative}%` }} className="bg-red-500 transition-all" title={`Negative: ${pcts.negative}%`} />
              </div>
              <div className="grid grid-cols-3 gap-2 text-center text-xs">
                <button
                  type="button"
                  onClick={() => setSentimentFilter(sentimentFilter === 'positive' ? 'all' : 'positive')}
                  className={`p-2 rounded-lg border transition-colors ${
                    sentimentFilter === 'positive' ? 'bg-emerald-900/40 border-emerald-500/70' : 'bg-gray-950/60 border-gray-800 hover:border-emerald-800'
                  }`}
                >
                  <div className="text-emerald-400 font-bold text-base">{counts.positive}</div>
                  <div className="text-gray-400">Positive ({pcts.positive}%)</div>
                </button>
                <button
                  type="button"
                  onClick={() => setSentimentFilter(sentimentFilter === 'neutral' ? 'all' : 'neutral')}
                  className={`p-2 rounded-lg border transition-colors ${
                    sentimentFilter === 'neutral' ? 'bg-slate-800 border-slate-500/70' : 'bg-gray-950/60 border-gray-800 hover:border-slate-700'
                  }`}
                >
                  <div className="text-slate-200 font-bold text-base">{counts.neutral}</div>
                  <div className="text-gray-400">Neutral ({pcts.neutral}%)</div>
                </button>
                <button
                  type="button"
                  onClick={() => setSentimentFilter(sentimentFilter === 'negative' ? 'all' : 'negative')}
                  className={`p-2 rounded-lg border transition-colors ${
                    sentimentFilter === 'negative' ? 'bg-red-900/40 border-red-500/70' : 'bg-gray-950/60 border-gray-800 hover:border-red-800'
                  }`}
                >
                  <div className="text-red-400 font-bold text-base">{counts.negative}</div>
                  <div className="text-gray-400">Negative ({pcts.negative}%)</div>
                </button>
              </div>
            </div>

            {/* Event Categories Strip */}
            <div className="lg:col-span-7 grid grid-cols-2 sm:grid-cols-4 gap-3">
              {[
                { key: 'earnings', label: 'Earnings Announcements', val: eventCounts.earnings || 0, icon: DollarSign, color: 'text-cyan-400' },
                { key: 'acquisition', label: 'Acquisitions / M&A', val: eventCounts.acquisitions || 0, icon: GitMerge, color: 'text-purple-400' },
                { key: 'regulatory', label: 'Regulatory Updates', val: eventCounts.regulatory || 0, icon: Scale, color: 'text-orange-400' },
                { key: 'official', label: 'Official Announcements', val: eventCounts.official_announcements || 0, icon: Building2, color: 'text-amber-400' },
              ].map((card) => {
                const Icon = card.icon;
                const active = categoryFilter === card.key;
                return (
                  <button
                    key={card.key}
                    type="button"
                    onClick={() => setCategoryFilter(active ? 'all' : card.key)}
                    className={`text-left bg-gray-900/60 border rounded-xl p-4 transition-all ${
                      active ? 'border-emerald-500 ring-1 ring-emerald-500/40 bg-emerald-950/30' : 'border-emerald-900/30 hover:border-emerald-700/60'
                    }`}
                  >
                    <Icon className={`w-4 h-4 ${card.color} mb-2`} />
                    <div className="text-2xl font-bold text-white">{card.val}</div>
                    <div className="text-xs text-gray-400 mt-0.5 leading-snug">{card.label}</div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Important Corporate Events & Investor Impact Analysis (Placed Before Conflicts & Uncertainty) */}
          <Card
            title="Important Corporate Events & Investor Impact Summary"
            icon={Building2}
            iconColor="text-cyan-400"
            badge={
              <span className="text-xs text-gray-400">
                Acquisitions, Earnings, Regulatory, Capital &amp; Official Filings ({data.corporate_event_summaries?.length || 0} Event Cluster{data.corporate_event_summaries?.length === 1 ? '' : 's'})
              </span>
            }
          >
            {data.corporate_event_summaries && data.corporate_event_summaries.length > 0 ? (
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                {data.corporate_event_summaries.map((ev) => {
                  const EvIcon = eventIcon(ev.event_key);
                  const sm = sentimentMeta(ev.dominant_sentiment);
                  const sb = ev.sentiment_breakdown || { positive: 0, neutral: 0, negative: 0 };
                  return (
                    <div
                      key={ev.event_key}
                      className="bg-gray-950/85 border border-emerald-900/40 rounded-xl p-4 flex flex-col justify-between space-y-3.5"
                    >
                      <div className="space-y-3">
                        {/* Card Header */}
                        <div className="flex items-center justify-between gap-2 flex-wrap">
                          <span className="text-sm font-bold text-white flex items-center gap-2">
                            <EvIcon className="w-4 h-4 text-cyan-400" />
                            {ev.event_title} ({ev.count})
                          </span>
                          <div className="flex items-center gap-1.5">
                            {ev.official_count > 0 && (
                              <span className="text-[10px] px-2 py-0.5 rounded-full bg-amber-900/40 text-amber-300 border border-amber-700/50 font-semibold">
                                {ev.official_count} Official
                              </span>
                            )}
                            <span className={`text-[11px] px-2.5 py-0.5 rounded-full font-semibold ${sm.cls}`}>
                              {sm.text}
                            </span>
                          </div>
                        </div>

                        {/* Event Sentiment Mix Strip */}
                        <div className="flex items-center gap-3 text-[11px] text-gray-400 bg-gray-900/70 px-3 py-1.5 rounded-lg border border-gray-800/80">
                          <span className="text-gray-500">Event Tone:</span>
                          <span className="text-emerald-400 font-semibold">{sb.positive} Pos</span>
                          <span>•</span>
                          <span className="text-slate-300">{sb.neutral} Neu</span>
                          <span>•</span>
                          <span className="text-red-400 font-semibold">{sb.negative} Neg</span>
                        </div>

                        {/* Synthesis Narrative */}
                        <div className="space-y-1">
                          <div className="text-[10px] font-bold uppercase tracking-wider text-cyan-400">
                            What Happened
                          </div>
                          <p className="text-xs text-gray-200 leading-relaxed">{ev.summary}</p>
                        </div>

                        {/* Investor Impact Explanation & Catalysts */}
                        <div className="bg-emerald-950/35 border border-emerald-800/40 rounded-lg p-3 space-y-2">
                          <div className="text-[10px] font-bold uppercase tracking-wider text-emerald-400">
                            Why It Matters to Investors
                          </div>
                          <p className="text-xs text-emerald-100 leading-relaxed">{ev.investor_impact}</p>
                          {ev.investor_catalysts && ev.investor_catalysts.length > 0 && (
                            <ul className="space-y-1 pt-1 border-t border-emerald-800/30">
                              {ev.investor_catalysts.map((pt, idx) => (
                                <li key={idx} className="text-[11px] text-emerald-200/90 flex items-start gap-1.5">
                                  <span className="text-emerald-400 mt-0.5">•</span>
                                  <span>{pt}</span>
                                </li>
                              ))}
                            </ul>
                          )}
                          {ev.risk_watch && (
                            <p className="text-[11px] text-amber-300/90 pt-1 font-medium">
                              {ev.risk_watch}
                            </p>
                          )}
                        </div>

                        {/* Supporting Headlines & Sources */}
                        {ev.highlights && ev.highlights.length > 0 && (
                          <div className="space-y-1.5">
                            <div className="text-[10px] font-bold uppercase tracking-wider text-gray-400">
                              Key Supporting Reports &amp; Filings ({ev.highlights.length})
                            </div>
                            <div className="space-y-1.5">
                              {ev.highlights.map((hl, idx) => {
                                const hsm = sentimentMeta(hl.sentiment);
                                return (
                                  <div
                                    key={idx}
                                    className="bg-gray-900/75 border border-gray-800/90 rounded-lg p-2 flex items-start justify-between gap-2 text-[11px]"
                                  >
                                    <div className="space-y-1 min-w-0">
                                      <div className="flex flex-wrap items-center gap-1.5">
                                        <span className={`px-1.5 py-0.2 rounded text-[10px] font-semibold ${hsm.cls}`}>
                                          {hsm.text}
                                        </span>
                                        {hl.is_official && (
                                          <span className="px-1.5 py-0.2 rounded text-[10px] bg-amber-900/40 text-amber-300 border border-amber-700/40">
                                            Official{hl.sec_form ? ` · ${hl.sec_form}` : ''}
                                          </span>
                                        )}
                                        <span className="text-gray-400 truncate">
                                          {hl.source} • {hl.published_display}
                                        </span>
                                      </div>
                                      <p className="text-gray-200 line-clamp-2">{hl.title}</p>
                                    </div>
                                    <a
                                      href={hl.source_url}
                                      target="_blank"
                                      rel="noopener noreferrer"
                                      className="text-cyan-400 hover:text-cyan-300 shrink-0 mt-0.5 inline-flex items-center gap-0.5 font-medium"
                                      title="Open Source"
                                    >
                                      Source <ExternalLink className="w-3 h-3" />
                                    </a>
                                  </div>
                                );
                              })}
                            </div>
                          </div>
                        )}
                      </div>

                      <div className="pt-2 border-t border-gray-800/80 flex items-center justify-between text-[11px] text-gray-400 gap-2 flex-wrap">
                        <span>
                          Lead Source: <strong className="text-gray-200">{ev.source}</strong> • {ev.published_display}
                        </span>
                        <a
                          href={ev.source_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-cyan-400 hover:text-cyan-300 font-medium flex items-center gap-1"
                        >
                          Open Lead Source <ExternalLink className="w-3 h-3" />
                        </a>
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <p className="text-xs text-gray-400">
                No distinct corporate event clusters detected in the latest headlines; see the individual news items below.
              </p>
            )}
          </Card>

          {/* Conflicting Reports & Uncertain Information Alerts */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            {/* Conflicting Reports */}
            <Card
              title="Conflicting Reports Detector"
              icon={conflicts.conflict_detected ? AlertTriangle : ShieldCheck}
              iconColor={conflicts.conflict_detected ? 'text-amber-400' : 'text-emerald-400'}
              badge={
                <span
                  className={`text-xs px-2.5 py-0.5 rounded-full font-semibold ${
                    conflicts.severity === 'High'
                      ? 'bg-red-900/50 text-red-300 border border-red-700/60'
                      : conflicts.severity === 'Moderate'
                      ? 'bg-amber-900/50 text-amber-300 border border-amber-700/60'
                      : 'bg-emerald-900/50 text-emerald-300 border border-emerald-700/60'
                  }`}
                >
                  Severity: {conflicts.severity || 'None'}
                </span>
              }
            >
              <p className="text-xs text-gray-300 mb-3">{conflicts.summary}</p>
              {conflicts.conflicts && conflicts.conflicts.length > 0 ? (
                <div className="space-y-3">
                  {conflicts.conflicts.map((c, i) => (
                    <div key={i} className="bg-gray-950/80 border border-amber-900/40 rounded-lg p-3 space-y-2.5">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-semibold text-amber-300">{c.topic}</span>
                        <span className="text-gray-500">Competing Signals</span>
                      </div>
                      <p className="text-[11px] text-gray-400">{c.explanation}</p>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
                        <div className="bg-emerald-950/30 border border-emerald-800/40 rounded-lg p-2.5 space-y-1">
                          <span className="text-[10px] font-bold uppercase text-emerald-400">Positive Report</span>
                          <p className="text-gray-200 font-medium line-clamp-3">{c.positive_article.title}</p>
                          <div className="flex items-center justify-between text-[11px] text-gray-400 pt-1">
                            <span>{c.positive_article.source}</span>
                            <a
                              href={c.positive_article.source_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="text-emerald-400 hover:underline flex items-center gap-0.5"
                            >
                              Source <ExternalLink className="w-3 h-3" />
                            </a>
                          </div>
                        </div>
                        <div className="bg-red-950/30 border border-red-800/40 rounded-lg p-2.5 space-y-1">
                          <span className="text-[10px] font-bold uppercase text-red-400">Negative Report</span>
                          <p className="text-gray-200 font-medium line-clamp-3">{c.negative_article.title}</p>
                          <div className="flex items-center justify-between text-[11px] text-gray-400 pt-1">
                            <span>{c.negative_article.source}</span>
                            <a
                              href={c.negative_article.source_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="text-red-400 hover:underline flex items-center gap-0.5"
                            >
                              Source <ExternalLink className="w-3 h-3" />
                            </a>
                          </div>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-xs text-emerald-300/80 bg-emerald-950/20 border border-emerald-900/30 rounded-lg p-3 flex items-center gap-2">
                  <CheckCircle2 className="w-4 h-4 shrink-0" />
                  No contradictory positive vs. negative claims detected for {data.ticker}.
                </div>
              )}
            </Card>

            {/* Uncertain Information */}
            <Card
              title="Uncertain & Unconfirmed Information"
              icon={ShieldAlert}
              iconColor={(uncertain.uncertain_count || 0) > 0 ? 'text-yellow-400' : 'text-emerald-400'}
              badge={
                <span className="text-xs px-2.5 py-0.5 rounded-full bg-yellow-900/40 text-yellow-300 border border-yellow-700/50 font-semibold">
                  {uncertain.uncertain_count || 0} Flagged
                </span>
              }
            >
              <p className="text-xs text-gray-300 mb-3">{uncertain.summary}</p>
              {uncertain.items && uncertain.items.length > 0 ? (
                <div className="space-y-2.5 max-h-[340px] overflow-y-auto pr-1">
                  {uncertain.items.map((u) => {
                    const sm = sentimentMeta(u.sentiment);
                    return (
                      <div key={u.id} className="bg-gray-950/80 border border-yellow-900/40 rounded-lg p-3 space-y-1.5">
                        <div className="flex items-start justify-between gap-2">
                          <p className="text-xs font-medium text-gray-100">{u.title}</p>
                          <span className={`text-[10px] px-2 py-0.5 rounded-full shrink-0 ${sm.cls}`}>{sm.text}</span>
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {(u.markers || []).map((m) => (
                            <span key={m} className="text-[10px] bg-yellow-950/70 text-yellow-300 border border-yellow-800/60 px-1.5 py-0.5 rounded font-mono">
                              &ldquo;{m}&rdquo;
                            </span>
                          ))}
                        </div>
                        <p className="text-[11px] text-gray-400">{u.reason}</p>
                        <div className="flex items-center justify-between text-[11px] text-gray-500 pt-0.5">
                          <span>{u.source} • {u.published_display}</span>
                          <a
                            href={u.source_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-yellow-400 hover:underline flex items-center gap-0.5"
                          >
                            Verify Source <ExternalLink className="w-3 h-3" />
                          </a>
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <div className="text-xs text-emerald-300/80 bg-emerald-950/20 border border-emerald-900/30 rounded-lg p-3 flex items-center gap-2">
                  <CheckCircle2 className="w-4 h-4 shrink-0" />
                  Current coverage uses direct factual reporting with minimal speculative phrasing.
                </div>
              )}
            </Card>
          </div>

          {/* Filterable News & Official Announcements Feed */}
          <Card
            title={`Financial News & Official Announcements Feed (${filteredArticles.length} / ${data.total_articles})`}
            icon={Newspaper}
            iconColor="text-emerald-400"
            badge={
              <div className="flex flex-wrap items-center gap-2">
                <div className="relative">
                  <Filter className="w-3.5 h-3.5 text-gray-500 absolute left-2.5 top-1/2 -translate-y-1/2" />
                  <input
                    value={headlineQuery}
                    onChange={(e) => setHeadlineQuery(e.target.value)}
                    placeholder="Filter headlines..."
                    className="bg-gray-800 border border-gray-700 focus:border-emerald-500 rounded-lg pl-8 pr-3 py-1 text-xs text-white outline-none w-44"
                  />
                </div>
              </div>
            }
          >
            {/* Interactive Filter Pills */}
            <div className="flex flex-wrap gap-2 mb-4 pb-3 border-b border-gray-800/80">
              {[
                { id: 'all', label: 'All Sentiments' },
                { id: 'positive', label: `Positive (${counts.positive})` },
                { id: 'neutral', label: `Neutral (${counts.neutral})` },
                { id: 'negative', label: `Negative (${counts.negative})` },
              ].map((pill) => (
                <button
                  key={pill.id}
                  type="button"
                  onClick={() => setSentimentFilter(pill.id)}
                  className={`px-3 py-1 rounded-full text-xs font-medium transition-colors ${
                    sentimentFilter === pill.id
                      ? 'bg-emerald-600 text-white'
                      : 'bg-gray-800/80 text-gray-400 hover:text-white'
                  }`}
                >
                  {pill.label}
                </button>
              ))}

              <span className="text-gray-700 self-center">|</span>

              {[
                { id: 'all', label: 'All Events' },
                { id: 'official', label: `Official (${eventCounts.official_announcements || 0})` },
                { id: 'earnings', label: `Earnings (${eventCounts.earnings || 0})` },
                { id: 'acquisition', label: `Acquisitions (${eventCounts.acquisitions || 0})` },
                { id: 'regulatory', label: `Regulatory (${eventCounts.regulatory || 0})` },
                { id: 'uncertain', label: `Uncertain (${uncertain.uncertain_count || 0})` },
              ].map((pill) => (
                <button
                  key={pill.id}
                  type="button"
                  onClick={() => setCategoryFilter(pill.id)}
                  className={`px-3 py-1 rounded-full text-xs font-medium transition-colors ${
                    categoryFilter === pill.id
                      ? 'bg-cyan-700 text-white'
                      : 'bg-gray-800/80 text-gray-400 hover:text-white'
                  }`}
                >
                  {pill.label}
                </button>
              ))}
            </div>

            {/* Articles List */}
            {filteredArticles.length === 0 ? (
              <div className="text-center py-8 text-xs text-gray-500">
                No news articles or announcements match the active filter.
              </div>
            ) : (
              <div className="space-y-3">
                {filteredArticles.map((art) => {
                  const sm = sentimentMeta(art.sentiment);
                  const SIcon = sm.icon;
                  return (
                    <div
                      key={art.id}
                      className="bg-gray-950/75 border border-gray-800 hover:border-emerald-800/60 rounded-xl p-4 transition-colors space-y-2.5"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div className="space-y-1.5 flex-1 min-w-[240px]">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold inline-flex items-center gap-1 ${sm.cls}`}>
                              <SIcon className="w-3 h-3" />
                              {sm.text} ({Math.round((art.confidence || 0) * 100)}%)
                            </span>

                            <span className={`px-2 py-0.5 rounded-full text-[11px] font-medium ${eventBadgeStyle(art.event_keys)}`}>
                              {art.primary_event}
                            </span>

                            {art.is_official_announcement && (
                              <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-900/40 text-amber-300 border border-amber-700/50">
                                Official Announcement{art.sec_form ? ` · Form ${art.sec_form}` : ''}
                              </span>
                            )}

                            {art.is_uncertain && (
                              <span className="px-2 py-0.5 rounded-full text-[11px] font-medium bg-yellow-900/40 text-yellow-300 border border-yellow-700/50">
                                Uncertain / Speculative
                              </span>
                            )}
                          </div>

                          <h4 className="text-sm font-semibold text-white leading-snug">{art.title}</h4>
                          {art.summary && (
                            <p className="text-xs text-gray-400 line-clamp-2">{art.summary}</p>
                          )}
                        </div>

                        <a
                          href={art.source_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="shrink-0 bg-gray-800 hover:bg-emerald-900/50 text-emerald-300 border border-gray-700 hover:border-emerald-600/60 px-3 py-1.5 rounded-lg text-xs font-medium inline-flex items-center gap-1.5 transition-colors"
                        >
                          Read Source
                          <ExternalLink className="w-3.5 h-3.5" />
                        </a>
                      </div>

                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-gray-500 pt-1 border-t border-gray-900">
                        <div className="flex items-center gap-3 flex-wrap">
                          <span className="text-gray-300 font-medium">{art.source}</span>
                          <span className="text-gray-600">({art.source_channel})</span>
                          <span className="flex items-center gap-1 text-gray-400">
                            <Calendar className="w-3 h-3" />
                            {art.published_display}
                          </span>
                        </div>
                        {art.probabilities && (
                          <div className="flex items-center gap-2 font-mono text-[10px] text-gray-400">
                            <span className="text-emerald-400">P+:{Math.round(art.probabilities.positive * 100)}%</span>
                            <span>P0:{Math.round(art.probabilities.neutral * 100)}%</span>
                            <span className="text-red-400">P-:{Math.round(art.probabilities.negative * 100)}%</span>
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </Card>

          {/* Disclaimer */}
          <p className="text-[11px] text-gray-500 text-center">{data.disclaimer}</p>
        </div>
      )}
    </div>
  );
}
