import React, { useState, useEffect, useCallback, useRef } from 'react';
import toast from 'react-hot-toast';
import {
  Search, Loader2, GitBranch, Play, CheckCircle2,
  AlertTriangle, XCircle, FileText, ShieldAlert, Download, Clock,
  Layers, Sparkles, Activity, Bot, Newspaper, TrendingUp,
  Info, GitMerge
} from 'lucide-react';
import api from '../api/axios';

const AGENT_OPTIONS = [
  { key: 'market_data', label: 'Market Data', icon: TrendingUp },
  { key: 'fundamental', label: 'Fundamental', icon: Bot },
  { key: 'technical', label: 'Technical', icon: Activity },
  { key: 'news', label: 'News & Sentiment', icon: Newspaper },
  { key: 'risk', label: 'Risk Analysis', icon: ShieldAlert },
];

const QUICK_PROMPTS = [
  {
    label: 'Full Research: Reliance (1Y)',
    query: 'Run comprehensive research and risk analysis for Reliance Industries over 1y',
    ticker: 'RELIANCE.NS',
    market: 'NSE',
  },
  {
    label: 'Full Due Diligence: Apple',
    query: 'Full investment research report for Apple including fundamentals, technicals, news and risk over 1y',
    ticker: 'AAPL',
    market: 'NASDAQ',
  },
  {
    label: 'Declining Stock Risk: Stellantis',
    query: 'Evaluate declining performance, drawdown, conflicts and risk for Stellantis over 2y',
    ticker: 'STLA',
    market: 'NYSE',
  },
  {
    label: 'Focused Tech + News: TCS',
    query: 'Check technical trends and news sentiment for TCS over 6 months',
    ticker: 'TCS.NS',
    market: 'NSE',
  },
];

const stepStatusBadge = (status) => {
  if (status === 'completed') return 'bg-emerald-900/50 text-emerald-300 border border-emerald-700/60';
  if (status === 'partial') return 'bg-amber-900/50 text-amber-300 border border-amber-700/60';
  if (status === 'unavailable' || status === 'failed') return 'bg-red-900/50 text-red-300 border border-red-700/60';
  if (status === 'retry_scheduled' || status === 'running') return 'bg-cyan-900/50 text-cyan-300 border border-cyan-700/60';
  return 'bg-gray-800 text-gray-400 border border-gray-700';
};

const recommendationBadge = (rec = '') => {
  const up = rec.toUpperCase();
  if (up.includes('ACCUMULATE') || up.includes('CONSTRUCTIVE')) {
    return 'bg-emerald-900/50 text-emerald-300 border border-emerald-700/60';
  }
  if (up.includes('AVOID') || up.includes('UNDERPERFORM') || up.includes('DEFENSIVE')) {
    return 'bg-red-900/50 text-red-300 border border-red-700/60';
  }
  return 'bg-amber-900/50 text-amber-300 border border-amber-700/60';
};

const agentVerdictTone = (tone) => {
  if (tone === 'positive') return 'bg-emerald-900/50 text-emerald-300 border border-emerald-700/60';
  if (tone === 'negative' || tone === 'unavailable') return 'bg-red-900/50 text-red-300 border border-red-700/60';
  return 'bg-amber-900/50 text-amber-300 border border-amber-700/60';
};

const agentIconByKey = (key) => {
  const found = AGENT_OPTIONS.find((a) => a.key === key);
  return found ? found.icon : Sparkles;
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

/* ─── Markdown Renderer Matching Existing Research Report Style ─── */
function MarkdownReportView({ markdown }) {
  if (!markdown) return null;
  return (
    <div className="space-y-1 text-sm">
      {markdown.split('\n').map((line, idx) => {
        if (line.startsWith('# ')) {
          return <h1 key={idx} className="text-xl font-bold text-white mt-2 mb-2">{line.substring(2)}</h1>;
        }
        if (line.startsWith('## ')) {
          return <h2 key={idx} className="text-base font-bold text-emerald-400 mt-5 mb-2 border-b border-emerald-900/40 pb-1">{line.substring(3)}</h2>;
        }
        if (line.startsWith('**') && line.includes('|')) {
          return <p key={idx} className="text-gray-300 font-medium text-xs mb-1">{line.replace(/\*\*/g, '')}</p>;
        }
        if (line.startsWith('- ')) {
          const clean = line.substring(2).replace(/\*\*/g, '');
          return (
            <div key={idx} className="flex items-start gap-2 text-xs py-0.5 text-gray-300">
              <span className="text-emerald-400 mt-0.5">•</span>
              <span>{clean}</span>
            </div>
          );
        }
        if (line.startsWith('---')) {
          return <hr key={idx} className="border-emerald-900/30 my-3" />;
        }
        if (line.startsWith('_') || (line.startsWith('*') && line.endsWith('*'))) {
          return <p key={idx} className="text-gray-400 text-xs italic mt-1">{line.replace(/[_*]/g, '')}</p>;
        }
        if (line.trim() === '') {
          return <div key={idx} className="h-1.5" />;
        }
        return <p key={idx} className="text-gray-300 text-xs leading-relaxed">{line.replace(/\*\*/g, '')}</p>;
      })}
    </div>
  );
}

export default function SupervisorAgentTab({ initialStock = null, onTaskSaved = null }) {
  const [query, setQuery] = useState(
    initialStock?.ticker
      ? `Run comprehensive research and risk analysis for ${initialStock.company_name || initialStock.ticker} (${initialStock.ticker}) over 1y`
      : 'Run comprehensive research and risk analysis for Reliance Industries over 1y'
  );
  const [tickerHint, setTickerHint] = useState(initialStock?.ticker || '');
  const [marketHint, setMarketHint] = useState(initialStock?.market || 'ALL');
  const [periodHint, setPeriodHint] = useState('');
  const [selectedAgents, setSelectedAgents] = useState([]); // empty = auto-infer from prompt
  const [maxRetries, setMaxRetries] = useState(2);
  const [failureSimMode, setFailureSimMode] = useState('none'); // none | news_transient | news_persistent
  const [saveToHistory, setSaveToHistory] = useState(true);

  const [loading, setLoading] = useState(false);
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const activeReqRef = useRef(0);

  const runSupervisor = useCallback(async (overrides = {}) => {
    const reqId = ++activeReqRef.current;
    setLoading(true);
    setError(null);

    const effQuery = overrides.query !== undefined ? overrides.query : query;
    const effTicker = overrides.ticker !== undefined ? overrides.ticker : tickerHint;
    const effMarket = overrides.market !== undefined ? overrides.market : marketHint;
    const effPeriod = overrides.period !== undefined ? overrides.period : periodHint;
    const effSim = overrides.failureSimMode !== undefined ? overrides.failureSimMode : failureSimMode;

    let simAgent = null;
    let simMode = 'persistent';
    if (effSim === 'news_transient') {
      simAgent = 'news';
      simMode = 'transient';
    } else if (effSim === 'news_persistent') {
      simAgent = 'news';
      simMode = 'persistent';
    }

    try {
      const res = await api.post('/agent/supervisor/run', {
        query: effQuery,
        ticker: effTicker ? effTicker.trim().toUpperCase() : null,
        market: effMarket && effMarket !== 'ALL' ? effMarket : null,
        period: effPeriod || null,
        requested_agents: selectedAgents.length > 0 ? selectedAgents : null,
        max_retries: Number(maxRetries),
        simulate_failure_agent: simAgent,
        simulate_failure_mode: simMode,
        save_to_history: saveToHistory,
      });

      if (reqId === activeReqRef.current) {
        setData(res.data);
        if (res.data?.saved_task_id) {
          toast.success(`Orchestration complete & saved to Research History (Task #${res.data.saved_task_id})!`);
          if (onTaskSaved) onTaskSaved();
        } else {
          toast.success('Supervisor LangGraph orchestration completed!');
        }
      }
    } catch (err) {
      if (reqId === activeReqRef.current) {
        const msg = err.response?.data?.detail || 'Supervisor orchestration failed.';
        setError(msg);
        toast.error(msg);
      }
    } finally {
      if (reqId === activeReqRef.current) {
        setLoading(false);
      }
    }
  }, [query, tickerHint, marketHint, periodHint, selectedAgents, maxRetries, failureSimMode, saveToHistory, onTaskSaved]);

  useEffect(() => {
    if (initialStock?.ticker) {
      const prompt = `Run comprehensive research and risk analysis for ${initialStock.company_name || initialStock.ticker} (${initialStock.ticker}) over 1y`;
      setQuery(prompt);
      setTickerHint(initialStock.ticker);
      setMarketHint(initialStock.market || 'ALL');
      runSupervisor({
        query: prompt,
        ticker: initialStock.ticker,
        market: initialStock.market || 'ALL',
      });
    }
  }, [initialStock?.ticker, initialStock?.market, initialStock?.company_name, initialStock?.requestKey]);

  const toggleAgentFilter = (key) => {
    setSelectedAgents((prev) =>
      prev.includes(key) ? prev.filter((item) => item !== key) : [...prev, key]
    );
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    runSupervisor();
  };

  const downloadMarkdownReport = () => {
    const md = data?.final_report?.markdown_content;
    if (!md) return;
    const blob = new Blob([md], { type: 'text/markdown;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${data?.parsed_request?.ticker || 'stock'}_research_report.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const parsed = data?.parsed_request || {};
  const plan = data?.plan || [];
  const valMap = data?.validation_results || {};
  const conflicts = data?.conflicting_findings || {};
  const outputs = data?.agent_outputs || {};
  const report = data?.final_report || {};

  return (
    <div className="space-y-6">
      {/* Header & Controls */}
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-semibold text-white flex items-center gap-2">
              <GitBranch className="w-5 h-5 text-emerald-400" />
              Supervisor Agent &amp; Multi-Agent Orchestration
            </h2>
          </div>
        </div>

        {/* Request Form */}
        <form onSubmit={handleSubmit} className="bg-gray-900/70 border border-emerald-900/40 rounded-xl p-4 space-y-4">
          <div className="flex flex-col md:flex-row gap-3">
            <div className="relative flex-1">
              <Search className="absolute left-3.5 top-3 w-4 h-4 text-gray-500" />
              <input
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  if (tickerHint) setTickerHint('');
                }}
                placeholder="Ask the Supervisor (e.g. 'Run full research and risk analysis for Infosys over 1y')..."
                className="w-full bg-gray-800/90 border border-gray-700 focus:border-emerald-500 rounded-xl pl-10 pr-4 py-2.5 text-sm text-white placeholder-gray-500 outline-none"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="bg-emerald-600 hover:bg-emerald-500 disabled:opacity-60 text-white text-sm font-semibold px-5 py-2.5 rounded-xl flex items-center justify-center gap-2 transition-colors shadow-lg shadow-emerald-900/30 whitespace-nowrap"
            >
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
              Run Orchestration
            </button>
          </div>

          {/* Configuration Controls */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs pt-1">
            <div>
              <label className="block text-gray-400 mb-1">Optional Ticker Override</label>
              <input
                value={tickerHint}
                onChange={(e) => setTickerHint(e.target.value)}
                placeholder="Auto-detect from prompt (or e.g. AAPL)"
                className="w-full bg-gray-800 border border-gray-700 focus:border-emerald-500 rounded-lg px-3 py-1.5 text-white outline-none font-mono"
              />
            </div>

            <div>
              <label className="block text-gray-400 mb-1">Max Retries per Failed Step</label>
              <select
                value={maxRetries}
                onChange={(e) => setMaxRetries(Number(e.target.value))}
                className="w-full bg-gray-800 border border-gray-700 focus:border-emerald-500 rounded-lg px-3 py-1.5 text-white outline-none"
              >
                <option value={0}>0 Retries (Fail Fast)</option>
                <option value={1}>1 Retry</option>
                <option value={2}>2 Retries (Default)</option>
                <option value={3}>3 Retries</option>
              </select>
            </div>

            <div>
              <label className="block text-gray-400 mb-1">Failure Recovery Demo Mode</label>
              <select
                value={failureSimMode}
                onChange={(e) => setFailureSimMode(e.target.value)}
                className="w-full bg-gray-800 border border-gray-700 focus:border-emerald-500 rounded-lg px-3 py-1.5 text-white outline-none"
              >
                <option value="none">Live Mode (No Simulated Failures)</option>
                <option value="news_transient">Demo: News Fail &rarr; Retry &rarr; Recover</option>
                <option value="news_persistent">Demo: News Fail &rarr; Retry &rarr; Unavailable</option>
              </select>
            </div>

            <div className="flex items-end pb-1">
              <label className="flex items-center gap-2 cursor-pointer text-gray-300 select-none">
                <input
                  type="checkbox"
                  checked={saveToHistory}
                  onChange={(e) => setSaveToHistory(e.target.checked)}
                  className="rounded border-gray-600 bg-gray-800 text-emerald-500 focus:ring-emerald-500"
                />
                <span>Save Report to Research History</span>
              </label>
            </div>
          </div>

          {/* Agent Pipeline Selection (empty = Supervisor infers from prompt) */}
          <div className="flex flex-wrap items-center gap-2 text-xs pt-2 border-t border-gray-800/80">
            <span className="text-gray-400 mr-1">Agent Plan:</span>
            <button
              type="button"
              onClick={() => setSelectedAgents([])}
              className={`px-2.5 py-1 rounded-lg border transition-colors ${
                selectedAgents.length === 0
                  ? 'bg-emerald-600 text-white border-emerald-500'
                  : 'bg-gray-800 text-gray-400 border-gray-700 hover:text-white'
              }`}
            >
              Auto-Plan from Query
            </button>
            {AGENT_OPTIONS.map((ag) => {
              const Icon = ag.icon;
              const active = selectedAgents.includes(ag.key);
              return (
                <button
                  key={ag.key}
                  type="button"
                  onClick={() => toggleAgentFilter(ag.key)}
                  className={`px-2.5 py-1 rounded-lg border flex items-center gap-1 transition-colors ${
                    active
                      ? 'bg-cyan-800/80 text-white border-cyan-500'
                      : 'bg-gray-800/70 text-gray-400 border-gray-700 hover:text-white'
                  }`}
                >
                  <Icon className="w-3 h-3" />
                  {ag.label}
                </button>
              );
            })}
          </div>
        </form>

        {/* Quick Select Prompts */}
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="text-gray-500">Quick Research Requests:</span>
          {QUICK_PROMPTS.map((qp) => (
            <button
              key={qp.label}
              type="button"
              onClick={() => {
                setQuery(qp.query);
                setTickerHint('');
                setMarketHint('ALL');
                setPeriodHint('');
                setSelectedAgents([]);
                runSupervisor({ query: qp.query, ticker: '', market: 'ALL', period: '' });
              }}
              className="px-2.5 py-1 rounded-lg bg-gray-800/80 hover:bg-emerald-900/40 text-gray-300 hover:text-emerald-300 border border-gray-700/80 transition-colors"
            >
              {qp.label}
            </button>
          ))}
        </div>
      </div>

      {/* Empty Prompt */}
      {!loading && !data && !error && (
        <div className="bg-gray-900/40 border border-dashed border-emerald-900/40 rounded-2xl p-10 text-center space-y-3">
          <GitBranch className="w-10 h-10 text-emerald-500/70 mx-auto" />
          <h3 className="text-white font-semibold">Launch Autonomous LangGraph Multi-Agent Orchestration</h3>
          <p className="text-gray-400 text-sm max-w-xl mx-auto">
            Enter a natural-language research request or click a preset above. The Supervisor Agent will parse intent, dispatch specialized agents, validate schemas, retry failures without fabricating missing data, detect conflicts, and compile a complete Markdown report.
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
            Supervisor LangGraph StateGraph is planning, dispatching specialized agents, validating results &amp; compiling the final report...
          </p>
        </div>
      )}

      {/* Results View */}
      {!loading && data && (
        <div className="space-y-6">
          {/* 1. Understood Request + Verdict Banner */}
          <div className="bg-gray-900/70 border border-emerald-800/40 rounded-xl p-5 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex items-center gap-2.5 flex-wrap">
                  <h3 className="text-xl font-bold text-white">{parsed.company_name}</h3>
                  <span className="font-mono text-xs bg-emerald-900/60 text-emerald-300 px-2.5 py-0.5 rounded-full border border-emerald-700/50">
                    {parsed.ticker}
                  </span>
                  <span className="text-xs bg-gray-800 text-gray-300 px-2.5 py-0.5 rounded-full">{parsed.market}</span>
                  <span className="text-xs bg-gray-800 text-cyan-300 px-2.5 py-0.5 rounded-full">Window: {parsed.period?.toUpperCase()}</span>
                  <span className="text-xs bg-gray-800 text-gray-300 px-2.5 py-0.5 rounded-full flex items-center gap-1">
                    <Clock className="w-3 h-3" /> {(data.total_duration_ms / 1000).toFixed(2)}s
                  </span>
                </div>
                <p className="text-xs text-gray-400 mt-1.5">
                  Parsed Intent: <strong className="text-emerald-300">{parsed.intent}</strong> — {parsed.intent_rationale}
                </p>
              </div>

              <div className={`px-4 py-2 rounded-xl flex items-center gap-2.5 ${recommendationBadge(report.recommendation)}`}>
                <Sparkles className="w-5 h-5" />
                <div>
                  <div className="text-[10px] uppercase tracking-wider opacity-80">Supervisor Verdict ({report.confidence} Confidence)</div>
                  <div className="text-sm font-bold leading-tight">{report.recommendation}</div>
                </div>
              </div>
            </div>

            <div className="bg-gray-950/70 border border-emerald-900/40 rounded-lg p-3.5 text-sm text-gray-200 leading-relaxed flex items-start gap-2.5">
              <Info className="w-4 h-4 text-emerald-400 mt-0.5 shrink-0" />
              <span>{report.executive_summary}</span>
            </div>
          </div>

          {/* 2. Execution Plan, Retry Tracking & Validation Results */}
          <Card
            title="Task Progress, Validation & Retry Ledger"
            icon={Layers}
            iconColor="text-cyan-400"
            badge={
              <span className="text-xs text-gray-400">
                Run ID: <code className="text-emerald-300">{data.run_id}</code>
              </span>
            }
          >
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-gray-800 text-gray-400 text-left">
                    <th className="py-2.5 px-2">Step</th>
                    <th className="py-2.5 px-2">Assigned Specialized Agent</th>
                    <th className="py-2.5 px-2">Execution Status</th>
                    <th className="py-2.5 px-2">Attempts</th>
                    <th className="py-2.5 px-2">Duration</th>
                    <th className="py-2.5 px-2">Validation Checks &amp; Notes</th>
                  </tr>
                </thead>
                <tbody>
                  {plan.map((step) => {
                    const vr = valMap[step.agent] || {};
                    return (
                      <tr key={step.step_no} className="border-b border-gray-900 last:border-b-0">
                        <td className="py-3 px-2 font-mono text-gray-400">#{step.step_no}</td>
                        <td className="py-3 px-2 font-semibold text-white">{step.label}</td>
                        <td className="py-3 px-2">
                          <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold uppercase ${stepStatusBadge(step.status)}`}>
                            {step.status}
                          </span>
                        </td>
                        <td className="py-3 px-2 font-mono text-gray-300">
                          {step.attempts} / {step.max_retries + 1}
                          {step.attempts > 1 && (
                            <span className="ml-1.5 text-[10px] text-cyan-300">(retried)</span>
                          )}
                        </td>
                        <td className="py-3 px-2 font-mono text-gray-400">
                          {step.duration_ms != null ? `${(step.duration_ms / 1000).toFixed(2)}s` : '—'}
                        </td>
                        <td className="py-3 px-2 space-y-1">
                          {(vr.checks_passed || []).map((c, idx) => (
                            <div key={idx} className="text-emerald-300 flex items-center gap-1 text-[11px]">
                              <CheckCircle2 className="w-3 h-3 shrink-0" />
                              <span>{c}</span>
                            </div>
                          ))}
                          {step.last_error && (
                            <div className="text-red-300 flex items-center gap-1 text-[11px]">
                              <XCircle className="w-3 h-3 shrink-0" />
                              <span>{step.last_error} — Marked unavailable (no data invented)</span>
                            </div>
                          )}
                          {(step.missing_fields || []).length > 0 && !step.last_error && (
                            <div className="text-amber-300 text-[11px]">
                              Gaps noted: {step.missing_fields.join(', ')}
                            </div>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Card>

          {/* 3. Conflicting Findings & Degraded Outputs */}
          <Card
            title="Supervisor Conflict & Consistency Check"
            icon={GitMerge}
            iconColor={conflicts.conflicts_detected ? 'text-amber-400' : 'text-emerald-400'}
            badge={
              <span className="text-xs px-2.5 py-0.5 rounded-full bg-gray-800 text-gray-300 border border-gray-700 font-semibold">
                Cross-Agent Agreement: {conflicts.agreement_score_pct ?? 100}%
              </span>
            }
          >
            <div className="space-y-3">
              {conflicts.degraded_or_unavailable_steps && conflicts.degraded_or_unavailable_steps.length > 0 && (
                <div className="bg-red-950/30 border border-red-800/50 rounded-xl p-3.5 space-y-1">
                  <div className="text-xs font-bold text-red-300 flex items-center gap-1.5">
                    <AlertTriangle className="w-4 h-4" />
                    Incomplete / Unavailable Agent Outputs Flagged (Zero Fabrication)
                  </div>
                  {conflicts.degraded_or_unavailable_steps.map((msg, i) => (
                    <p key={i} className="text-xs text-red-200/90 pl-5">• {msg}</p>
                  ))}
                </div>
              )}

              {conflicts.conflicts && conflicts.conflicts.length > 0 ? (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {conflicts.conflicts.map((c, idx) => (
                    <div key={idx} className="bg-amber-950/20 border border-amber-800/50 rounded-xl p-3.5 space-y-1.5">
                      <div className="flex items-center justify-between gap-2 text-xs">
                        <strong className="text-amber-300">{c.pair}</strong>
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-amber-900/60 text-amber-200 border border-amber-700/50">
                          {c.severity}
                        </span>
                      </div>
                      <div className="text-[11px] font-medium text-white">{c.type}</div>
                      <p className="text-[11px] text-gray-300">{c.implication}</p>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-xs text-emerald-300 bg-emerald-950/20 border border-emerald-900/30 rounded-lg p-3 flex items-center gap-2">
                  <CheckCircle2 className="w-4 h-4 shrink-0" />
                  No major conflicting findings detected across completed specialized agents.
                </div>
              )}
            </div>
          </Card>

          {/* 4. Triggered Final Report */}
          {data.report_triggered && report.markdown_content && (
            <Card
              title={report.title || 'Generated Multi-Agent Final Report'}
              icon={FileText}
              iconColor="text-emerald-400"
              badge={
                <div className="flex items-center gap-2">
                  {data.saved_task_id && (
                    <span className="text-xs px-2.5 py-0.5 rounded-full bg-emerald-900/50 text-emerald-300 border border-emerald-700/60">
                      Saved to Research History (#{data.saved_task_id})
                    </span>
                  )}
                  <button
                    type="button"
                    onClick={downloadMarkdownReport}
                    className="bg-gray-800 hover:bg-gray-700 text-gray-200 text-xs px-3 py-1 rounded-lg border border-gray-700 flex items-center gap-1.5 transition-colors"
                  >
                    <Download className="w-3.5 h-3.5 text-cyan-400" />
                    Download .MD
                  </button>
                </div>
              }
            >
              <div className="space-y-4">
                {report.agent_verdicts && report.agent_verdicts.length > 0 && (
                  <div className="space-y-2.5">
                    <div className="text-xs font-semibold text-gray-300 uppercase tracking-wider">
                      Individual Agent Verdicts
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                      {report.agent_verdicts.map((av) => {
                        const AgIcon = agentIconByKey(av.agent);
                        return (
                          <div
                            key={av.agent}
                            className="bg-gray-950/90 border border-emerald-900/40 rounded-xl p-3.5 space-y-2"
                          >
                            <div className="flex items-start justify-between gap-2">
                              <span className="text-xs font-bold text-white flex items-center gap-1.5">
                                <AgIcon className="w-3.5 h-3.5 text-cyan-400 shrink-0" />
                                {av.label}
                              </span>
                              <span className={`text-[10px] px-2 py-0.5 rounded-full font-semibold shrink-0 ${agentVerdictTone(av.tone)}`}>
                                {av.verdict}
                              </span>
                            </div>
                            <p className="text-[11px] text-gray-400 leading-relaxed">{av.rationale}</p>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}

                <div className="bg-gray-950/85 border border-emerald-900/40 rounded-xl p-5">
                  <MarkdownReportView markdown={report.markdown_content} />
                </div>
              </div>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
