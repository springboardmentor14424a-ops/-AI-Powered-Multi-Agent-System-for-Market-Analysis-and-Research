import { useState } from 'react';
import api from '../api/axios';
import {
  FileSpreadsheet,
  SlidersHorizontal,
  Newspaper,
  ShieldAlert,
  Brain,
  CheckCircle,
  AlertCircle,
  ExternalLink,
  Loader2,
  TrendingUp,
  TrendingDown,
  Sparkles,
  ChevronRight,
  ShieldCheck,
  Layers,
  FileText,
  Download,
  Printer,
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  ResponsiveContainer,
  ComposedChart,
  Area,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
} from 'recharts';

const ForecastTooltip = ({ active, payload, label }) => {
  if (active && payload && payload.length) {
    const p = payload[0]?.payload || {};
    return (
      <div className="bg-[#0a0e1a]/95 backdrop-blur-xl border border-white/10 rounded-xl p-3 shadow-2xl text-xs space-y-1 z-50">
        <p className="text-slate-400 font-medium">
          {label} {p.type === 'forecast' ? '(Projected)' : '(Historical)'}
        </p>
        {p.actual_price != null && (
          <p className="text-blue-300 font-bold">Actual Close: ${Number(p.actual_price).toFixed(2)}</p>
        )}
        {p.predicted_price != null && (
          <p className="text-cyan-300 font-bold">Predicted Target: ${Number(p.predicted_price).toFixed(2)}</p>
        )}
        {p.lower_band != null && p.upper_band != null && p.type === 'forecast' && (
          <p className="text-slate-400">
            80% Range: ${Number(p.lower_band).toFixed(2)} – ${Number(p.upper_band).toFixed(2)}
          </p>
        )}
      </div>
    );
  }
  return null;
};

const WeeklyPredictionChart = ({ prediction, symbol }) => {
  if (!prediction || !prediction.forecast_series || prediction.forecast_series.length === 0) {
    return null;
  }

  const isBullish = prediction.expected_change_pct >= 0;
  const forecastColor = isBullish ? '#10b981' : '#f43f5e';
  const chartData = prediction.forecast_series.map((pt) => ({
    ...pt,
    confidence_band:
      pt.lower_band != null && pt.upper_band != null ? [pt.lower_band, pt.upper_band] : null,
  }));

  const bridgePoint = [...prediction.forecast_series]
    .reverse()
    .find((pt) => pt.type === 'historical');

  return (
    <div className="p-5 bg-gradient-to-br from-white/[0.03] to-cyan-500/[0.03] border border-cyan-500/20 rounded-xl space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <TrendingUp className="w-4 h-4 text-cyan-400" />
            <h4 className="text-xs font-bold text-white uppercase tracking-wider">
              LangGraph 1-Week (5-Trading-Day) Future Price Prediction — {symbol}
            </h4>
          </div>
          <p className="text-[11px] text-slate-400 mt-0.5">{prediction.methodology}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`px-2.5 py-1 rounded-full text-xs font-bold border ${
              isBullish
                ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                : 'bg-rose-500/15 text-rose-300 border-rose-500/30'
            }`}
          >
            {prediction.direction}: {isBullish ? '+' : ''}
            {prediction.expected_change_pct}% (1W)
          </span>
          <span className="px-2.5 py-1 rounded-full text-xs font-semibold bg-cyan-500/10 text-cyan-300 border border-cyan-500/30">
            Confidence: {prediction.confidence_pct}%
          </span>
        </div>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="p-3 bg-white/[0.03] border border-white/5 rounded-lg">
          <div className="text-[10px] text-slate-400 uppercase">Current Price</div>
          <div className="text-sm font-bold text-white mt-0.5">
            ${prediction.current_price?.toFixed(2)}
          </div>
        </div>
        <div className="p-3 bg-white/[0.03] border border-white/5 rounded-lg">
          <div className="text-[10px] text-slate-400 uppercase">1-Week Target</div>
          <div className={`text-sm font-bold mt-0.5 ${isBullish ? 'text-emerald-400' : 'text-rose-400'}`}>
            ${prediction.predicted_price_1w?.toFixed(2)}
          </div>
        </div>
        <div className="p-3 bg-white/[0.03] border border-white/5 rounded-lg">
          <div className="text-[10px] text-slate-400 uppercase">Projected 80% Low</div>
          <div className="text-sm font-bold text-slate-200 mt-0.5">
            ${prediction.expected_range_low?.toFixed(2)}
          </div>
        </div>
        <div className="p-3 bg-white/[0.03] border border-white/5 rounded-lg">
          <div className="text-[10px] text-slate-400 uppercase">Projected 80% High</div>
          <div className="text-sm font-bold text-slate-200 mt-0.5">
            ${prediction.expected_range_high?.toFixed(2)}
          </div>
        </div>
      </div>

      {/* Interactive Recharts Forecast Graph */}
      <div className="w-full h-[250px] pt-1">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={chartData} margin={{ top: 10, right: 15, bottom: 5, left: 5 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
            <XAxis
              dataKey="date"
              tick={{ fill: '#94a3b8', fontSize: 10 }}
              axisLine={{ stroke: 'rgba(255,255,255,0.1)' }}
              tickLine={false}
              tickFormatter={(val) => val.slice(5)}
            />
            <YAxis
              tick={{ fill: '#94a3b8', fontSize: 10 }}
              axisLine={{ stroke: 'rgba(255,255,255,0.1)' }}
              tickLine={false}
              domain={['auto', 'auto']}
              tickFormatter={(val) => `$${Number(val).toFixed(0)}`}
            />
            <Tooltip content={<ForecastTooltip />} />
            {bridgePoint && (
              <ReferenceLine
                x={bridgePoint.date}
                stroke="#38bdf8"
                strokeDasharray="4 4"
                label={{
                  value: 'Forecast Start',
                  position: 'top',
                  fill: '#38bdf8',
                  fontSize: 10,
                }}
              />
            )}
            <Area
              type="monotone"
              dataKey="confidence_band"
              name="80% Confidence Cone"
              stroke="none"
              fill={forecastColor}
              fillOpacity={0.16}
              isAnimationActive={false}
            />
            <Line
              type="monotone"
              dataKey="actual_price"
              name="Historical Close"
              stroke="#60a5fa"
              strokeWidth={2.2}
              dot={{ r: 2.5, fill: '#60a5fa' }}
              connectNulls={false}
              isAnimationActive={false}
            />
            <Line
              type="monotone"
              dataKey="predicted_price"
              name="1-Week Forecast"
              stroke={forecastColor}
              strokeWidth={2.5}
              strokeDasharray="6 4"
              dot={{ r: 3.5, fill: forecastColor, stroke: '#0a0e1a', strokeWidth: 1.5 }}
              connectNulls={false}
              isAnimationActive={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      <div className="flex flex-wrap items-center justify-end gap-4 text-[11px] text-slate-400">
        <span className="flex items-center gap-1.5">
          <span className="w-3 h-0.5 bg-blue-400 inline-block" /> Recent 10-Day Price
        </span>
        <span className="flex items-center gap-1.5">
          <span
            className="w-3 h-0.5 inline-block border-t-2 border-dashed"
            style={{ borderColor: forecastColor }}
          />{' '}
          Next 1-Week Trajectory
        </span>
        <span className="flex items-center gap-1.5">
          <span
            className="w-3 h-2.5 rounded-sm inline-block opacity-40"
            style={{ backgroundColor: forecastColor }}
          />{' '}
          80% Volatility Range
        </span>
      </div>
    </div>
  );
};

const MultiAgentHub = ({ data, loading, symbol, onRefresh }) => {
  const [activeTab, setActiveTab] = useState('overview'); // 'overview' | 'fundamental' | 'technical' | 'news' | 'risk'
  const [exportingPdf, setExportingPdf] = useState(false);

  if (loading) {
    const pipelineStages = [
      'Request Planner',
      'Fundamental Agent',
      'Technical Agent',
      'News & Sentiment',
      'Risk Analysis',
      'Validation & Consensus',
      'Report Generator',
    ];
    return (
      <div className="glass-card rounded-2xl p-6 sm:p-8 border border-cyan-500/20 space-y-5">
        <div className="flex flex-col items-center justify-center py-4 space-y-3 text-center">
          <Loader2 className="w-8 h-8 animate-spin text-cyan-400" />
          <p className="text-white font-semibold text-sm">
            Research Task Status: Orchestrating LangGraph Multi-Agent Pipeline for {symbol}...
          </p>
          <p className="text-slate-400 text-xs max-w-lg">
            Planning research steps, fetching verified balance sheets &amp; market prices, computing SMA/EMA/RSI/MACD, analyzing Finnhub/Yahoo headlines, and validating consensus.
          </p>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2">
          {pipelineStages.map((stage, idx) => (
            <div
              key={stage}
              className="p-2.5 rounded-xl bg-white/[0.03] border border-cyan-500/20 text-center space-y-1"
            >
              <div className="text-[10px] font-bold text-cyan-300">STEP {idx + 1}</div>
              <div className="text-[11px] font-semibold text-white truncate">{stage}</div>
              <div className="text-[10px] text-amber-300 flex items-center justify-center gap-1">
                <span className="w-1.5 h-1.5 rounded-full bg-amber-400 animate-pulse" />
                Running
              </div>
            </div>
          ))}
        </div>
      </div>
    );
  }

  if (!data) {
    return null;
  }

  const {
    fundamental,
    technical,
    news_sentiment,
    risk,
    composite_verdict,
    composite_score,
    risk_adjusted_conviction,
    supervisor_engine,
    execution_trace,
    parsed_request,
    research_plan,
    unavailable_agents,
    detected_conflicts,
    conflict_resolutions,
    weekly_prediction,
    validation_report,
    generated_report,
    performance_metrics,
    history_id,
    investment_memo,
    executive_summary,
  } = data;

  const handleDownloadReport = (format) => {
    if (!generated_report) return;
    const content = format === 'html' ? generated_report.html_report : generated_report.markdown_report;
    const mime = format === 'html' ? 'text/html;charset=utf-8' : 'text/markdown;charset=utf-8';
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${symbol}_Research_Report.${format}`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const handleDownloadPdf = async () => {
    if (!generated_report) return;
    setExportingPdf(true);
    try {
      const res = await api.post(
        '/agents/report/export',
        { report: generated_report, format: 'pdf' },
        { responseType: 'blob' }
      );
      const blob = new Blob([res.data], { type: 'application/pdf' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${symbol}_Research_Report.pdf`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error('Binary PDF download failed, falling back to print dialog:', err);
      handlePrintReport();
    } finally {
      setExportingPdf(false);
    }
  };

  const handlePrintReport = () => {
    if (!generated_report?.html_report) return;
    const win = window.open('', '_blank');
    if (win) {
      win.document.open();
      win.document.write(generated_report.html_report);
      win.document.close();
      win.focus();
      setTimeout(() => win.print(), 300);
    }
  };

  const tabs = [
    { id: 'overview', label: 'Executive Synthesis', icon: Brain },
    { id: 'supervisor', label: 'LangGraph Supervisor', icon: Layers },
    {
      id: 'validation',
      label: `Validation & Conflicts${validation_report ? ` (${validation_report.conflict_count})` : ''}`,
      icon: ShieldCheck,
    },
    { id: 'report', label: 'Report Agent', icon: FileText },
    { id: 'fundamental', label: 'Fundamental Agent', icon: FileSpreadsheet },
    { id: 'technical', label: 'Technical Agent', icon: SlidersHorizontal },
    { id: 'news', label: 'News & Sentiment', icon: Newspaper },
    { id: 'risk', label: 'Risk Analysis', icon: ShieldAlert },
  ];

  return (
    <div className="glass-card rounded-2xl p-6 border border-cyan-500/20 space-y-6">
      {/* Top Header Banner: CIO Verdict & Multi-Agent Score */}
      <div className="flex flex-wrap items-center justify-between gap-4 pb-5 border-b border-white/10">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="w-2.5 h-2.5 rounded-full bg-cyan-400 animate-pulse" />
            <h3 className="text-lg font-bold text-white tracking-wide">
              Multi-Agent Stock Research Intelligence
            </h3>
            <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-cyan-500/10 text-cyan-300 border border-cyan-500/30">
              {supervisor_engine || 'LangGraph StateGraph Supervisor'}
            </span>
          </div>
          <p className="text-xs text-slate-400">
            Real market telemetry orchestrated by LangGraph Supervisor &amp; Quantitative Python Engines
          </p>
        </div>

        <div className="flex items-center gap-4">
          <div className="text-right">
            <div className="text-[11px] font-medium text-slate-400 uppercase tracking-wider">
              Composite Verdict
            </div>
            <div className="text-base font-extrabold text-cyan-300">
              {composite_verdict || 'Analysis Complete'}
            </div>
            {risk_adjusted_conviction != null && (
              <div className="text-[11px] text-emerald-300 font-semibold">
                Conviction: {risk_adjusted_conviction.toFixed(0)}/100
              </div>
            )}
          </div>
          <div className="flex items-center justify-center w-14 h-14 rounded-2xl bg-gradient-to-br from-cyan-500/20 to-blue-600/20 border border-cyan-500/40 text-cyan-300 font-extrabold text-lg shadow-lg shadow-cyan-500/10">
            {composite_score != null ? composite_score.toFixed(0) : 'N/A'}
          </div>
        </div>
      </div>

      {/* Research Task Status Summary Strip */}
      <div className="p-3.5 bg-white/[0.02] border border-white/10 rounded-xl flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider mr-1">
            Research Task Status:
          </span>
          {research_plan && research_plan.length > 0 ? (
            research_plan.map((st) => {
              const pillCls =
                st.status === 'completed'
                  ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                  : st.status === 'unavailable' || st.status === 'failed'
                  ? 'bg-amber-500/15 text-amber-300 border-amber-500/30'
                  : 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30';
              return (
                <span
                  key={st.task_id}
                  className={`px-2 py-0.5 rounded-md border text-[10px] font-semibold ${pillCls}`}
                  title={st.error_message || st.objective}
                >
                  {st.assigned_agent.replace(' Analysis Agent', '').replace(' Agent', '')}: {st.status}
                </span>
              );
            })
          ) : (
            <span className="px-2 py-0.5 rounded-md border bg-emerald-500/15 text-emerald-300 border-emerald-500/30 text-[10px] font-semibold">
              All Pipeline Tasks Completed
            </span>
          )}
        </div>
        <div className="flex items-center gap-2 text-[10px]">
          {parsed_request?.research_scope && (
            <span className="px-2 py-0.5 rounded bg-cyan-500/10 text-cyan-300 border border-cyan-500/25 uppercase font-bold">
              Scope: {parsed_request.research_scope}
            </span>
          )}
          {history_id != null && (
            <span className="px-2 py-0.5 rounded bg-emerald-500/10 text-emerald-300 border border-emerald-500/25 font-semibold">
              Saved #{history_id}
            </span>
          )}
        </div>
      </div>

      {/* Navigation Sub-Tabs */}
      <div className="flex flex-wrap items-center gap-1.5 p-1 bg-white/[0.03] border border-white/5 rounded-xl">
        {tabs.map((tab) => {
          const Icon = tab.icon;
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`flex items-center gap-2 px-3.5 py-2 rounded-lg text-xs font-semibold transition-all ${
                isActive
                  ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40 shadow-sm'
                  : 'text-slate-400 hover:text-white hover:bg-white/5'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {tab.label}
            </button>
          );
        })}
      </div>

      {/* Tab 1: Executive Overview */}
      {activeTab === 'overview' && (
        <div className="space-y-6">
          {/* Executive CIO Summary Card */}
          <div className="p-4 bg-gradient-to-br from-white/[0.04] to-cyan-500/[0.03] border border-cyan-500/20 rounded-xl space-y-2">
            <div className="flex items-center gap-2 text-cyan-300 text-xs font-bold uppercase tracking-wider">
              <Sparkles className="w-4 h-4" /> Chief Investment Officer Synthesis
            </div>
            <p className="text-slate-200 text-xs leading-relaxed">
              {executive_summary}
            </p>
          </div>

          {/* 1-Week Future Price Forecast Graph */}
          <WeeklyPredictionChart prediction={weekly_prediction} symbol={symbol} />

          {/* 4 Agent Metric Preview Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {/* Fundamental Agent Preview */}
            <div
              onClick={() => setActiveTab('fundamental')}
              className="p-4 bg-white/[0.03] hover:bg-white/[0.05] border border-white/5 hover:border-emerald-500/30 rounded-xl transition-all cursor-pointer group"
            >
              <div className="flex items-center justify-between mb-2">
                <span className="text-[11px] font-semibold text-slate-400 uppercase">Fundamental</span>
                <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                  {fundamental?.financial_health_score}/100
                </span>
              </div>
              <div className="text-lg font-bold text-white group-hover:text-emerald-300 transition-colors">
                {fundamental?.strengths?.length || 0} Strengths
              </div>
              <p className="text-[11px] text-slate-400 mt-1 line-clamp-2">
                {fundamental?.financial_health_summary}
              </p>
              <div className="mt-3 flex items-center gap-1 text-[11px] text-emerald-400 font-medium">
                View Health Report <ChevronRight className="w-3 h-3" />
              </div>
            </div>

            {/* Technical Agent Preview */}
            <div
              onClick={() => setActiveTab('technical')}
              className="p-4 bg-white/[0.03] hover:bg-white/[0.05] border border-white/5 hover:border-cyan-500/30 rounded-xl transition-all cursor-pointer group"
            >
              <div className="flex items-center justify-between mb-2">
                <span className="text-[11px] font-semibold text-slate-400 uppercase">Technical</span>
                <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-cyan-500/15 text-cyan-300 border border-cyan-500/30">
                  {technical?.overall_signal}
                </span>
              </div>
              <div className="text-lg font-bold text-white group-hover:text-cyan-300 transition-colors">
                Signal: {technical?.signal_score > 0 ? `+${technical?.signal_score}` : technical?.signal_score}
              </div>
              <p className="text-[11px] text-slate-400 mt-1 line-clamp-2">
                RSI: {technical?.indicators?.rsi_14?.toFixed(1) || 'N/A'} | MACD Hist: {technical?.indicators?.macd_hist > 0 ? `+${technical?.indicators?.macd_hist?.toFixed(2)}` : technical?.indicators?.macd_hist?.toFixed(2)}
              </p>
              <div className="mt-3 flex items-center gap-1 text-[11px] text-cyan-400 font-medium">
                View Signals & Overlays <ChevronRight className="w-3 h-3" />
              </div>
            </div>

            {/* News & Sentiment Preview */}
            <div
              onClick={() => setActiveTab('news')}
              className="p-4 bg-white/[0.03] hover:bg-white/[0.05] border border-white/5 hover:border-blue-500/30 rounded-xl transition-all cursor-pointer group"
            >
              <div className="flex items-center justify-between mb-2">
                <span className="text-[11px] font-semibold text-slate-400 uppercase">News & Sentiment</span>
                <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                  news_sentiment?.overall_sentiment === 'Positive'
                    ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                    : news_sentiment?.overall_sentiment === 'Negative'
                    ? 'bg-rose-500/15 text-rose-300 border border-rose-500/30'
                    : 'bg-slate-500/15 text-slate-300 border border-slate-500/30'
                }`}>
                  {news_sentiment?.overall_sentiment}
                </span>
              </div>
              <div className="text-lg font-bold text-white group-hover:text-blue-300 transition-colors">
                Score: {news_sentiment?.overall_score > 0 ? `+${news_sentiment?.overall_score}` : news_sentiment?.overall_score}
              </div>
              <p className="text-[11px] text-slate-400 mt-1 line-clamp-2">
                {news_sentiment?.positive_count} Pos / {news_sentiment?.negative_count} Neg ({news_sentiment?.articles?.length || 0} Articles)
              </p>
              <div className="mt-3 flex items-center gap-1 text-[11px] text-blue-400 font-medium">
                Browse Articles & Links <ChevronRight className="w-3 h-3" />
              </div>
            </div>

            {/* Risk Agent Preview */}
            <div
              onClick={() => setActiveTab('risk')}
              className="p-4 bg-white/[0.03] hover:bg-white/[0.05] border border-white/5 hover:border-purple-500/30 rounded-xl transition-all cursor-pointer group"
            >
              <div className="flex items-center justify-between mb-2">
                <span className="text-[11px] font-semibold text-slate-400 uppercase">Risk Profile</span>
                <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                  risk?.risk_level === 'Low'
                    ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                    : risk?.risk_level === 'High'
                    ? 'bg-rose-500/15 text-rose-300 border border-rose-500/30'
                    : 'bg-amber-500/15 text-amber-300 border border-amber-500/30'
                }`}>
                  {risk?.risk_level} Risk
                </span>
              </div>
              <div className="text-lg font-bold text-white group-hover:text-purple-300 transition-colors">
                Score: {risk?.risk_score}/100
              </div>
              <p className="text-[11px] text-slate-400 mt-1 line-clamp-2">
                Vol: {risk?.volatility_annualized}% | Beta: {risk?.beta != null ? `${risk.beta}x` : 'N/A'} | Max DD: {risk?.max_drawdown}%
              </p>
              <div className="mt-3 flex items-center gap-1 text-[11px] text-purple-400 font-medium">
                Examine Risk Exposures <ChevronRight className="w-3 h-3" />
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Tab 2: Fundamental Analysis Agent */}
      {activeTab === 'fundamental' && fundamental && (
        <div className="space-y-6">
          {/* Health Score & Key Ratios */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="p-4 bg-white/[0.03] border border-white/5 rounded-xl">
              <span className="text-xs font-semibold text-slate-400 uppercase">Health Score</span>
              <div className="text-3xl font-extrabold text-emerald-400 mt-1">
                {fundamental.financial_health_score}/100
              </div>
              <p className="text-xs text-slate-400 mt-1">{fundamental.financial_health_summary}</p>
            </div>

            <div className="p-4 bg-white/[0.03] border border-white/5 rounded-xl">
              <span className="text-xs font-semibold text-slate-400 uppercase">Revenue & Income</span>
              <div className="text-xl font-bold text-white mt-1">
                {fundamental.revenue != null ? `$${(fundamental.revenue / 1e9).toFixed(1)}B` : 'N/A'}
              </div>
              <p className="text-xs text-slate-400 mt-1">
                Net Income: {fundamental.net_income != null ? `$${(fundamental.net_income / 1e9).toFixed(1)}B` : 'N/A'}
              </p>
            </div>

            <div className="p-4 bg-white/[0.03] border border-white/5 rounded-xl">
              <span className="text-xs font-semibold text-slate-400 uppercase">Earnings & Debt</span>
              <div className="text-xl font-bold text-white mt-1">
                EPS: {fundamental.eps != null ? `$${fundamental.eps.toFixed(2)}` : 'N/A'}
              </div>
              <p className="text-xs text-slate-400 mt-1">
                Total Debt: {fundamental.total_debt != null ? `$${(fundamental.total_debt / 1e9).toFixed(1)}B` : 'N/A'}
              </p>
            </div>
          </div>

          {/* Ratios Breakdown */}
          <div className="p-4 bg-white/[0.02] border border-white/5 rounded-xl">
            <h4 className="text-xs font-bold text-white uppercase tracking-wider mb-3">
              Calculated Financial Ratios
            </h4>
            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3">
              {[
                { label: 'P/E Ratio', val: fundamental.ratios?.pe_ratio != null ? `${fundamental.ratios.pe_ratio.toFixed(1)}x` : 'N/A' },
                { label: 'EPS', val: fundamental.ratios?.eps != null ? `$${fundamental.ratios.eps.toFixed(2)}` : 'N/A' },
                { label: 'ROE', val: fundamental.ratios?.roe != null ? `${fundamental.ratios.roe.toFixed(1)}%` : 'N/A' },
                { label: 'Debt / Equity', val: fundamental.ratios?.debt_to_equity != null ? `${fundamental.ratios.debt_to_equity.toFixed(2)}x` : 'N/A' },
                { label: 'Current Ratio', val: fundamental.ratios?.current_ratio != null ? `${fundamental.ratios.current_ratio.toFixed(2)}x` : 'N/A' },
                { label: 'Net Margin', val: fundamental.ratios?.net_profit_margin != null ? `${fundamental.ratios.net_profit_margin.toFixed(1)}%` : 'N/A' },
                { label: 'ROA', val: fundamental.ratios?.roa != null ? `${fundamental.ratios.roa.toFixed(1)}%` : 'N/A' },
              ].map((r) => (
                <div key={r.label} className="p-2.5 bg-white/[0.03] rounded-lg border border-white/5">
                  <div className="text-[10px] text-slate-400">{r.label}</div>
                  <div className="text-xs font-bold text-white mt-0.5">{r.val}</div>
                </div>
              ))}
            </div>
          </div>

          {/* Strengths & Weaknesses */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="p-4 bg-emerald-500/[0.04] border border-emerald-500/20 rounded-xl space-y-2">
              <div className="flex items-center gap-2 text-emerald-400 font-bold text-xs uppercase">
                <CheckCircle className="w-4 h-4" /> Financial Strengths ({fundamental.strengths.length})
              </div>
              <ul className="space-y-1.5 text-xs text-slate-300">
                {fundamental.strengths.length > 0 ? (
                  fundamental.strengths.map((s, idx) => (
                    <li key={idx} className="flex items-start gap-2">
                      <span className="text-emerald-400 mt-0.5">•</span>
                      <span>{s}</span>
                    </li>
                  ))
                ) : (
                  <li className="text-slate-500">No dominant financial strengths detected.</li>
                )}
              </ul>
            </div>

            <div className="p-4 bg-rose-500/[0.04] border border-rose-500/20 rounded-xl space-y-2">
              <div className="flex items-center gap-2 text-rose-400 font-bold text-xs uppercase">
                <AlertCircle className="w-4 h-4" /> Financial Weaknesses ({fundamental.weaknesses.length})
              </div>
              <ul className="space-y-1.5 text-xs text-slate-300">
                {fundamental.weaknesses.length > 0 ? (
                  fundamental.weaknesses.map((w, idx) => (
                    <li key={idx} className="flex items-start gap-2">
                      <span className="text-rose-400 mt-0.5">•</span>
                      <span>{w}</span>
                    </li>
                  ))
                ) : (
                  <li className="text-slate-500">No critical balance sheet vulnerabilities detected.</li>
                )}
              </ul>
            </div>
          </div>

          {/* AI Financial Health Executive Report */}
          <div className="p-5 bg-white/[0.03] border border-white/10 rounded-xl space-y-3">
            <div className="flex items-center gap-2 text-cyan-300 font-bold text-xs uppercase tracking-wider">
              <Brain className="w-4 h-4" /> Google Gemini Financial Health Report
            </div>
            <div className="text-xs text-slate-200 leading-relaxed whitespace-pre-line bg-black/30 p-4 rounded-lg font-mono">
              {fundamental.ai_generated_report}
            </div>
          </div>
        </div>
      )}

      {/* Tab 3: Technical Analysis Agent */}
      {activeTab === 'technical' && technical && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="p-4 bg-white/[0.03] border border-white/5 rounded-xl">
              <span className="text-xs font-semibold text-slate-400 uppercase">Technical Posture</span>
              <div className="text-2xl font-extrabold text-cyan-300 mt-1">
                {technical.overall_signal}
              </div>
              <p className="text-xs text-slate-400 mt-1">
                Signal Conviction Score: {technical.signal_score > 0 ? `+${technical.signal_score}` : technical.signal_score} / 100
              </p>
            </div>

            <div className="p-4 bg-white/[0.03] border border-white/5 rounded-xl">
              <span className="text-xs font-semibold text-slate-400 uppercase">Momentum & Oscillators</span>
              <div className="text-xl font-bold text-white mt-1">
                RSI(14): {technical.indicators?.rsi_14 != null ? technical.indicators.rsi_14.toFixed(1) : 'N/A'}
              </div>
              <p className="text-xs text-slate-400 mt-1">
                MACD Hist: {technical.indicators?.macd_hist != null ? technical.indicators.macd_hist.toFixed(3) : 'N/A'}
              </p>
            </div>

            <div className="p-4 bg-white/[0.03] border border-white/5 rounded-xl">
              <span className="text-xs font-semibold text-slate-400 uppercase">Moving Averages</span>
              <div className="text-xs text-slate-300 space-y-1 mt-1">
                <div>SMA 20: ${technical.indicators?.sma_20?.toFixed(2) || 'N/A'}</div>
                <div>SMA 50: ${technical.indicators?.sma_50?.toFixed(2) || 'N/A'}</div>
                <div>SMA 200: ${technical.indicators?.sma_200?.toFixed(2) || 'N/A'}</div>
              </div>
            </div>
          </div>

          {/* Technical Summary */}
          <div className="p-4 bg-cyan-500/[0.04] border border-cyan-500/20 rounded-xl">
            <p className="text-xs text-slate-200 leading-relaxed font-medium">
              {technical.summary}
            </p>
          </div>

          {/* Bullish & Bearish Signals */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="p-4 bg-emerald-500/[0.04] border border-emerald-500/20 rounded-xl space-y-2">
              <div className="flex items-center gap-2 text-emerald-400 font-bold text-xs uppercase">
                <TrendingUp className="w-4 h-4" /> Bullish Indicators ({technical.bullish_signals.length})
              </div>
              <ul className="space-y-1.5 text-xs text-slate-300">
                {technical.bullish_signals.length > 0 ? (
                  technical.bullish_signals.map((sig, idx) => (
                    <li key={idx} className="flex items-start gap-2">
                      <span className="text-emerald-400 mt-0.5">✔</span>
                      <span>{sig}</span>
                    </li>
                  ))
                ) : (
                  <li className="text-slate-500">No active bullish confirmations.</li>
                )}
              </ul>
            </div>

            <div className="p-4 bg-rose-500/[0.04] border border-rose-500/20 rounded-xl space-y-2">
              <div className="flex items-center gap-2 text-rose-400 font-bold text-xs uppercase">
                <TrendingDown className="w-4 h-4" /> Bearish Indicators ({technical.bearish_signals.length})
              </div>
              <ul className="space-y-1.5 text-xs text-slate-300">
                {technical.bearish_signals.length > 0 ? (
                  technical.bearish_signals.map((sig, idx) => (
                    <li key={idx} className="flex items-start gap-2">
                      <span className="text-rose-400 mt-0.5">✖</span>
                      <span>{sig}</span>
                    </li>
                  ))
                ) : (
                  <li className="text-slate-500">No active bearish cautions.</li>
                )}
              </ul>
            </div>
          </div>
        </div>
      )}

      {/* Tab 4: News & Sentiment Agent */}
      {activeTab === 'news' && news_sentiment && (
        <div className="space-y-6">
          {/* Header metrics */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="p-4 bg-white/[0.03] border border-white/5 rounded-xl">
              <span className="text-xs font-semibold text-slate-400 uppercase">Overall Sentiment</span>
              <div className="text-2xl font-extrabold text-white mt-1 flex items-center gap-2">
                <span className={`px-2.5 py-0.5 rounded text-sm font-bold ${
                  news_sentiment.overall_sentiment === 'Positive'
                    ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                    : news_sentiment.overall_sentiment === 'Negative'
                    ? 'bg-rose-500/15 text-rose-300 border border-rose-500/30'
                    : 'bg-slate-500/15 text-slate-300 border border-slate-500/30'
                }`}>
                  {news_sentiment.overall_sentiment}
                </span>
                <span className="text-xs text-slate-400 font-normal">
                  Score: {news_sentiment.overall_score > 0 ? `+${news_sentiment.overall_score}` : news_sentiment.overall_score}
                </span>
              </div>
            </div>

            <div className="p-4 bg-white/[0.03] border border-white/5 rounded-xl">
              <span className="text-xs font-semibold text-slate-400 uppercase">Article Breakdown</span>
              <div className="text-xs text-slate-300 space-y-1 mt-1">
                <span className="text-emerald-400 font-semibold">{news_sentiment.positive_count} Positive</span> |{' '}
                <span className="text-rose-400 font-semibold">{news_sentiment.negative_count} Negative</span> |{' '}
                <span className="text-slate-400 font-semibold">{news_sentiment.neutral_count} Neutral</span>
              </div>
              <p className="text-[11px] text-slate-500 mt-1">
                {news_sentiment.articles?.length || 0} total headlines queried
              </p>
            </div>

            <div className="p-4 bg-white/[0.03] border border-white/5 rounded-xl">
              <span className="text-xs font-semibold text-slate-400 uppercase">News Data Feeds</span>
              <div className="text-xs text-cyan-300 font-semibold mt-1">
                Finnhub Financial News API
              </div>
              <p className="text-[11px] text-slate-400 mt-1">
                Live articles with source attributions & publication timestamps
              </p>
            </div>
          </div>

          {/* AI Executive News Synthesis */}
          <div className="p-4 bg-white/[0.03] border border-white/10 rounded-xl space-y-2">
            <div className="flex items-center gap-2 text-cyan-300 font-bold text-xs uppercase tracking-wider">
              <Sparkles className="w-4 h-4" /> Gemini AI News & Catalyst Synthesis
            </div>
            <p className="text-xs text-slate-200 leading-relaxed">
              {news_sentiment.executive_summary}
            </p>
          </div>

          {/* Real Articles List with Source, Date, URL */}
          <div className="space-y-3">
            <h4 className="text-xs font-bold text-white uppercase tracking-wider">
              Curated Financial Articles & Links
            </h4>
            {news_sentiment.articles && news_sentiment.articles.length > 0 ? (
              <div className="space-y-3">
                {news_sentiment.articles.map((art, idx) => (
                  <div
                    key={idx}
                    className="p-4 bg-white/[0.02] hover:bg-white/[0.04] border border-white/5 hover:border-cyan-500/20 rounded-xl transition-all space-y-2"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-white/10 text-slate-300 border border-white/10">
                          {art.source}
                        </span>
                        <span className="text-[11px] text-slate-400">
                          {art.published_at}
                        </span>
                      </div>
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                        art.sentiment === 'Positive'
                          ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                          : art.sentiment === 'Negative'
                          ? 'bg-rose-500/15 text-rose-300 border border-rose-500/30'
                          : 'bg-slate-500/15 text-slate-300 border border-slate-500/30'
                      }`}>
                        {art.sentiment} ({art.sentiment_score > 0 ? `+${art.sentiment_score}` : art.sentiment_score})
                      </span>
                    </div>

                    <h5 className="font-semibold text-white text-xs leading-snug">
                      {art.headline}
                    </h5>

                    {art.description && (
                      <p className="text-[11px] text-slate-400 leading-relaxed line-clamp-2">
                        {art.description}
                      </p>
                    )}

                    <div className="pt-2 flex items-center justify-end">
                      <a
                        href={art.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-cyan-400 hover:text-cyan-300 hover:underline"
                      >
                        Read Original Article <ExternalLink className="w-3 h-3" />
                      </a>
                    </div>
                  </div>
                ))}
              </div>
            ) : news.availability_status === 'Unavailable' ? (
              <div className="p-4 rounded-xl bg-amber-500/10 border border-amber-500/25 text-amber-200 text-xs space-y-1">
                <div className="font-bold flex items-center gap-2">
                  <AlertCircle className="w-4 h-4 text-amber-400" />
                  News &amp; Sentiment Analysis Unavailable
                </div>
                <p className="text-slate-300 leading-relaxed">
                  {news.unavailable_reason || 'No verifiable news articles were retrieved after configured retries. No headlines were fabricated.'}
                </p>
              </div>
            ) : (
              <p className="text-slate-500 text-xs py-4 text-center">
                No recent financial headlines found for this ticker.
              </p>
            )}
          </div>
        </div>
      )}

      {/* Tab 5: Risk Analysis Agent */}
      {activeTab === 'risk' && risk && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="p-4 bg-white/[0.03] border border-white/5 rounded-xl">
              <span className="text-xs font-semibold text-slate-400 uppercase">Risk Classification</span>
              <div className="text-2xl font-extrabold text-white mt-1 flex items-center gap-2">
                <span className={`px-2.5 py-0.5 rounded text-sm font-bold ${
                  risk.risk_level === 'Low'
                    ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                    : risk.risk_level === 'High'
                    ? 'bg-rose-500/15 text-rose-300 border border-rose-500/30'
                    : 'bg-amber-500/15 text-amber-300 border border-amber-500/30'
                }`}>
                  {risk.risk_level} Risk
                </span>
                <span className="text-xs text-slate-400">Score: {risk.risk_score}/100</span>
              </div>
            </div>

            <div className="p-4 bg-white/[0.03] border border-white/5 rounded-xl">
              <span className="text-xs font-semibold text-slate-400 uppercase">Volatility & Beta</span>
              <div className="text-xl font-bold text-white mt-1">
                Annualized Vol: {risk.volatility_annualized}%
              </div>
              <p className="text-xs text-slate-400 mt-1">
                Market Beta (vs SPY): {risk.beta != null ? `${risk.beta}x` : 'N/A'}
              </p>
            </div>

            <div className="p-4 bg-white/[0.03] border border-white/5 rounded-xl">
              <span className="text-xs font-semibold text-slate-400 uppercase">Drawdown & Std Dev</span>
              <div className="text-xl font-bold text-rose-400 mt-1">
                Max Drawdown: {risk.max_drawdown}%
              </div>
              <p className="text-xs text-slate-400 mt-1">
                Daily Std Dev: {risk.standard_deviation_daily}% (Annualized: {risk.standard_deviation_annualized}%)
              </p>
            </div>
          </div>

          {/* Risk Summary */}
          <div className="p-4 bg-purple-500/[0.04] border border-purple-500/20 rounded-xl">
            <p className="text-xs text-slate-200 leading-relaxed font-medium">
              {risk.summary}
            </p>
          </div>

          {/* Identified Market Risks */}
          <div className="p-5 bg-white/[0.03] border border-white/10 rounded-xl space-y-3">
            <h4 className="text-xs font-bold text-white uppercase tracking-wider flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 text-rose-400" /> Identified Financial & Market Risks
            </h4>
            <div className="space-y-2">
              {risk.market_risks && risk.market_risks.length > 0 ? (
                risk.market_risks.map((r, idx) => (
                  <div
                    key={idx}
                    className="p-3 bg-white/[0.02] border border-white/5 rounded-lg flex items-start gap-2 text-xs text-slate-300"
                  >
                    <span className="text-rose-400 mt-0.5">•</span>
                    <span>{r}</span>
                  </div>
                ))
              ) : (
                <p className="text-slate-500 text-xs">No extraordinary risks flagged.</p>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Tab: LangGraph Supervisor Agent */}
      {activeTab === 'supervisor' && (
        <div className="space-y-6">
          {/* Supervisor Metrics */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="p-4 bg-white/[0.03] border border-white/5 rounded-xl">
              <span className="text-xs font-semibold text-slate-400 uppercase">Supervisor Engine</span>
              <div className="text-base font-extrabold text-cyan-300 mt-1">
                {supervisor_engine || 'LangGraph StateGraph'}
              </div>
              <p className="text-xs text-slate-400 mt-1">
                {execution_trace?.length || 0} graph transitions executed
              </p>
            </div>

            <div className="p-4 bg-white/[0.03] border border-white/5 rounded-xl">
              <span className="text-xs font-semibold text-slate-400 uppercase">Risk-Adjusted Conviction</span>
              <div className="text-2xl font-extrabold text-emerald-400 mt-1">
                {risk_adjusted_conviction != null ? `${risk_adjusted_conviction.toFixed(1)} / 100` : 'N/A'}
              </div>
              <p className="text-xs text-slate-400 mt-1">
                Composite Rating: {composite_verdict} ({composite_score}/100)
              </p>
            </div>

            <div className="p-4 bg-white/[0.03] border border-white/5 rounded-xl">
              <span className="text-xs font-semibold text-slate-400 uppercase">Conflict Resolution</span>
              <div className="text-2xl font-extrabold text-amber-300 mt-1">
                {detected_conflicts?.length || 0} Check(s)
              </div>
              <p className="text-xs text-slate-400 mt-1">
                Cross-agent consensus validated
              </p>
            </div>
          </div>

          {/* Understood Research Intent & Focus Areas */}
          {parsed_request && (
            <div className="p-4 bg-cyan-500/[0.04] border border-cyan-500/20 rounded-xl space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-bold text-cyan-300 uppercase tracking-wider flex items-center gap-2">
                  <Brain className="w-4 h-4" /> Understood Research Request
                </span>
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="px-2 py-0.5 rounded bg-cyan-500/15 border border-cyan-500/30 text-cyan-200 text-[10px] font-bold uppercase">
                    Scope: {parsed_request.research_scope}
                  </span>
                  {(parsed_request.focus_areas || []).map((area) => (
                    <span
                      key={area}
                      className="px-2 py-0.5 rounded bg-white/5 border border-white/10 text-slate-300 text-[10px] font-semibold capitalize"
                    >
                      {area}
                    </span>
                  ))}
                </div>
              </div>
              <p className="text-xs text-slate-300 leading-relaxed">
                {parsed_request.intent_summary}
              </p>
            </div>
          )}

          {/* Unavailable Agents Banner (No Fabricated Data Guarantee) */}
          {unavailable_agents && unavailable_agents.length > 0 && (
            <div className="p-4 bg-amber-500/10 border border-amber-500/30 rounded-xl flex items-start gap-3 text-xs">
              <AlertCircle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
              <div className="space-y-1">
                <div className="font-bold text-amber-300">
                  Unavailable Analysis Domains ({unavailable_agents.join(', ')})
                </div>
                <p className="text-slate-300 leading-relaxed">
                  The Supervisor exhausted configured retries for these specialized agents and marked them Unavailable rather than fabricating data. Remaining available agents were dynamically re-weighted for the final report.
                </p>
              </div>
            </div>
          )}

          {/* Planned Research Steps & Task Progress Board */}
          {research_plan && research_plan.length > 0 && (
            <div className="p-5 bg-white/[0.02] border border-white/10 rounded-xl space-y-3">
              <div className="flex items-center justify-between gap-2">
                <h4 className="text-xs font-bold text-white uppercase tracking-wider flex items-center gap-2">
                  <Sparkles className="w-4 h-4 text-cyan-400" /> Supervisor Research Plan &amp; Task Progress
                </h4>
                <span className="text-[11px] text-slate-400">
                  {research_plan.filter((s) => s.status === 'completed').length}/{research_plan.length} Completed
                </span>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                {research_plan.map((step) => {
                  const statusClasses =
                    step.status === 'completed'
                      ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                      : step.status === 'unavailable' || step.status === 'failed'
                      ? 'bg-amber-500/15 text-amber-300 border-amber-500/30'
                      : step.status === 'retrying'
                      ? 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30'
                      : 'bg-slate-500/15 text-slate-300 border-slate-500/30';
                  return (
                    <div
                      key={step.task_id}
                      className="p-3 bg-white/[0.03] border border-white/5 rounded-lg space-y-1.5 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2 min-w-0">
                          <span className="w-5 h-5 rounded-full bg-cyan-500/15 text-cyan-300 border border-cyan-500/25 flex items-center justify-center font-bold text-[10px] shrink-0">
                            {step.step_order}
                          </span>
                          <span className="font-semibold text-white truncate">
                            {step.assigned_agent}
                          </span>
                        </div>
                        <span className={`px-2 py-0.5 rounded border text-[10px] font-bold uppercase shrink-0 ${statusClasses}`}>
                          {step.status}
                        </span>
                      </div>
                      <p className="text-[11px] text-slate-400 leading-snug">{step.objective}</p>
                      <div className="flex items-center justify-between text-[10px] text-slate-500 pt-0.5">
                        <span>Attempts: {step.attempts} / {(step.max_retries ?? 0) + 1}</span>
                        <span>{step.latency_ms != null ? `${step.latency_ms} ms` : '—'}</span>
                      </div>
                      {step.error_message && (
                        <p className="text-[10px] text-amber-300/90 bg-amber-500/5 border border-amber-500/15 rounded px-2 py-1">
                          {step.error_message}
                        </p>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* Performance & Cost Telemetry Strip */}
          {performance_metrics && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 p-4 bg-white/[0.02] border border-white/10 rounded-xl">
              <div>
                <div className="text-[10px] text-slate-400 uppercase font-semibold">Response Time</div>
                <div className="text-sm font-bold text-cyan-300 mt-0.5">
                  {performance_metrics.total_latency_sec}s ({performance_metrics.total_latency_ms}ms)
                </div>
              </div>
              <div>
                <div className="text-[10px] text-slate-400 uppercase font-semibold">Cost per Research Task</div>
                <div className="text-sm font-bold text-emerald-300 mt-0.5">
                  ${Number(performance_metrics.estimated_cost_usd || 0).toFixed(6)}
                </div>
              </div>
              <div>
                <div className="text-[10px] text-slate-400 uppercase font-semibold">LLM Calls / Tokens</div>
                <div className="text-sm font-bold text-white mt-0.5">
                  {performance_metrics.llm_calls} calls ({(performance_metrics.estimated_input_tokens || 0) + (performance_metrics.estimated_output_tokens || 0)} tok)
                </div>
              </div>
              <div>
                <div className="text-[10px] text-slate-400 uppercase font-semibold">Execution Mode</div>
                <div className="text-[11px] font-semibold text-slate-300 mt-0.5 truncate" title={performance_metrics.execution_mode}>
                  {performance_metrics.execution_mode}
                </div>
              </div>
            </div>
          )}

          {/* 1-Week Future Prediction Graph */}
          <WeeklyPredictionChart prediction={weekly_prediction} symbol={symbol} />

          {/* Detected Conflicts & Resolutions */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="p-4 bg-amber-500/[0.04] border border-amber-500/20 rounded-xl space-y-2">
              <div className="flex items-center gap-2 text-amber-300 font-bold text-xs uppercase">
                <AlertCircle className="w-4 h-4" /> Cross-Agent Signal Checks
              </div>
              <ul className="space-y-2 text-xs text-slate-300">
                {detected_conflicts && detected_conflicts.length > 0 ? (
                  detected_conflicts.map((c, idx) => (
                    <li key={idx} className="flex items-start gap-2">
                      <span className="text-amber-400 mt-0.5">•</span>
                      <span>{c}</span>
                    </li>
                  ))
                ) : (
                  <li className="text-slate-500">All agent signals aligned.</li>
                )}
              </ul>
            </div>

            <div className="p-4 bg-cyan-500/[0.04] border border-cyan-500/20 rounded-xl space-y-2">
              <div className="flex items-center gap-2 text-cyan-300 font-bold text-xs uppercase">
                <ShieldCheck className="w-4 h-4" /> Supervisor Resolutions
              </div>
              <ul className="space-y-2 text-xs text-slate-300">
                {conflict_resolutions && conflict_resolutions.length > 0 ? (
                  conflict_resolutions.map((r, idx) => (
                    <li key={idx} className="flex items-start gap-2">
                      <span className="text-cyan-400 mt-0.5">✔</span>
                      <span>{r}</span>
                    </li>
                  ))
                ) : (
                  <li className="text-slate-500">Consensus maintained.</li>
                )}
              </ul>
            </div>
          </div>

          {/* LangGraph Execution Trace */}
          {execution_trace && execution_trace.length > 0 && (
            <div className="p-5 bg-white/[0.02] border border-white/10 rounded-xl space-y-3">
              <h4 className="text-xs font-bold text-white uppercase tracking-wider flex items-center gap-2">
                <Layers className="w-4 h-4 text-cyan-400" /> LangGraph StateGraph Execution Trace
              </h4>
              <div className="space-y-2">
                {execution_trace.map((item) => (
                  <div
                    key={item.step}
                    className="p-3 bg-white/[0.03] border border-white/5 rounded-lg flex flex-wrap items-start justify-between gap-2 text-xs"
                  >
                    <div className="flex items-start gap-3">
                      <span className="px-2 py-0.5 rounded bg-cyan-500/15 text-cyan-300 font-mono font-bold text-[10px]">
                        #{item.step}
                      </span>
                      <div>
                        <div className="font-semibold text-white">
                          {item.role}{' '}
                          <span className="text-[10px] font-mono text-slate-400">({item.node})</span>
                          {item.latency_ms != null && (
                            <span className="ml-2 px-1.5 py-0.5 rounded bg-white/5 text-[10px] text-cyan-300 font-mono">
                              {item.latency_ms} ms
                            </span>
                          )}
                        </div>
                        <p className="text-slate-300 mt-0.5">{item.decision}</p>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Institutional Investment Memo */}
          {investment_memo && (
            <div className="p-5 bg-white/[0.03] border border-white/10 rounded-xl space-y-3">
              <div className="flex items-center gap-2 text-cyan-300 font-bold text-xs uppercase tracking-wider">
                <Sparkles className="w-4 h-4" /> Institutional Research Memo
              </div>
              <div className="text-xs text-slate-200 leading-relaxed whitespace-pre-line bg-black/30 p-4 rounded-lg font-mono">
                {investment_memo}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Tab: Output Validation & Conflicting Findings */}
      {activeTab === 'validation' && (
        <div className="space-y-6">
          {validation_report ? (
            <>
              {/* Validation Banner */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div className="p-4 bg-white/[0.03] border border-white/5 rounded-xl">
                  <span className="text-xs font-semibold text-slate-400 uppercase">Validation Status</span>
                  <div className="mt-1 flex items-center gap-2">
                    <span
                      className={`px-2.5 py-0.5 rounded text-xs font-bold border ${
                        validation_report.overall_valid
                          ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                          : 'bg-amber-500/15 text-amber-300 border-amber-500/30'
                      }`}
                    >
                      {validation_report.overall_valid ? 'ALL OUTPUTS VALID' : 'WARNINGS FLAGGED'}
                    </span>
                  </div>
                  <p className="text-xs text-slate-400 mt-2">{validation_report.summary}</p>
                </div>

                <div className="p-4 bg-white/[0.03] border border-white/5 rounded-xl">
                  <span className="text-xs font-semibold text-slate-400 uppercase">Integrity &amp; Completeness</span>
                  <div className="text-3xl font-extrabold text-cyan-300 mt-1">
                    {validation_report.validation_score}/100
                  </div>
                  <p className="text-xs text-slate-400 mt-1">
                    Across {validation_report.checks?.length || 0} specialized agents
                  </p>
                </div>

                <div className="p-4 bg-white/[0.03] border border-white/5 rounded-xl">
                  <span className="text-xs font-semibold text-slate-400 uppercase">Conflicting Findings</span>
                  <div className="text-3xl font-extrabold text-amber-300 mt-1">
                    {validation_report.conflict_count}
                  </div>
                  <p className="text-xs text-slate-400 mt-1">
                    Cross-agent contradictions flagged &amp; resolved
                  </p>
                </div>
              </div>

              {/* Per-Agent Validation Audit Cards */}
              <div className="space-y-3">
                <h4 className="text-xs font-bold text-white uppercase tracking-wider">
                  Per-Agent Output Validation Checks
                </h4>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {validation_report.checks?.map((chk) => (
                    <div
                      key={chk.agent_name}
                      className="p-4 bg-white/[0.02] border border-white/10 rounded-xl space-y-2"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-white">{chk.agent_name}</span>
                        <span
                          className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                            chk.is_valid
                              ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                              : 'bg-rose-500/15 text-rose-300 border-rose-500/30'
                          }`}
                        >
                          {chk.is_valid ? 'VALID' : 'INVALID'} ({chk.completeness_score}%)
                        </span>
                      </div>
                      <div className="text-[11px] text-slate-400">
                        Validated Metrics: <span className="text-slate-200 font-semibold">{chk.validated_metrics_count}</span>
                      </div>
                      {chk.warnings && chk.warnings.length > 0 ? (
                        <ul className="text-[11px] text-amber-300 space-y-1 pt-1 border-t border-white/5">
                          {chk.warnings.map((w, i) => (
                            <li key={i}>• {w}</li>
                          ))}
                        </ul>
                      ) : (
                        <p className="text-[11px] text-emerald-400/80 pt-1 border-t border-white/5">
                          ✔ All numeric bounds, completeness, and consistency checks passed.
                        </p>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              {/* Conflicting Findings Details */}
              <div className="space-y-3">
                <h4 className="text-xs font-bold text-white uppercase tracking-wider flex items-center gap-2">
                  <AlertCircle className="w-4 h-4 text-amber-400" /> Identified Cross-Agent Conflicting Findings
                </h4>
                {validation_report.conflicting_findings && validation_report.conflicting_findings.length > 0 ? (
                  <div className="space-y-3">
                    {validation_report.conflicting_findings.map((cf) => (
                      <div
                        key={cf.conflict_id}
                        className="p-4 bg-white/[0.03] border border-amber-500/25 rounded-xl space-y-2"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <span
                              className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                                cf.severity === 'High'
                                  ? 'bg-rose-500/15 text-rose-300 border-rose-500/30'
                                  : cf.severity === 'Moderate'
                                  ? 'bg-amber-500/15 text-amber-300 border-amber-500/30'
                                  : 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30'
                              }`}
                            >
                              {cf.severity} Severity
                            </span>
                            <h5 className="text-xs font-bold text-white">{cf.title}</h5>
                          </div>
                          <div className="flex flex-wrap gap-1">
                            {cf.agents_involved?.map((ag) => (
                              <span
                                key={ag}
                                className="px-2 py-0.5 rounded bg-white/5 border border-white/10 text-[10px] text-slate-300"
                              >
                                {ag}
                              </span>
                            ))}
                          </div>
                        </div>
                        <p className="text-xs text-slate-300 leading-relaxed">{cf.description}</p>
                        <div className="p-2.5 bg-cyan-500/[0.06] border border-cyan-500/20 rounded-lg text-[11px] text-cyan-200">
                          <strong>Resolution:</strong> {cf.resolution}
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="p-4 bg-emerald-500/[0.05] border border-emerald-500/20 rounded-xl text-xs text-emerald-300">
                    ✔ No conflicting findings detected across Fundamental, Technical, Sentiment, Risk, and 1-Week Forecast agents.
                  </div>
                )}
              </div>
            </>
          ) : (
            <p className="text-xs text-slate-400">Validation report unavailable.</p>
          )}
        </div>
      )}

      {/* Tab: Report Generation Agent */}
      {activeTab === 'report' && (
        <div className="space-y-6">
          {generated_report ? (
            <>
              {/* Report Header & Export Controls */}
              <div className="p-5 bg-gradient-to-br from-white/[0.04] to-blue-500/[0.05] border border-cyan-500/25 rounded-xl flex flex-wrap items-center justify-between gap-4">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <FileText className="w-4 h-4 text-cyan-400" />
                    <h4 className="text-sm font-bold text-white">{generated_report.report_title}</h4>
                  </div>
                  <p className="text-[11px] text-slate-400">
                    Rating: <span className="text-cyan-300 font-semibold">{generated_report.rating}</span> ({generated_report.composite_score}/100) | Conviction: {generated_report.risk_adjusted_conviction}/100 | Risk: {generated_report.risk_level}
                    {history_id != null && (
                      <span className="ml-2 px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 font-semibold">
                        Stored in DB (#{history_id})
                      </span>
                    )}
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    onClick={handleDownloadPdf}
                    disabled={exportingPdf}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-emerald-500/20 hover:bg-emerald-500/30 disabled:opacity-50 text-emerald-200 border border-emerald-500/40 transition-all"
                  >
                    {exportingPdf ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5" />}
                    Download .PDF
                  </button>
                  <button
                    onClick={() => handleDownloadReport('md')}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-cyan-500/20 hover:bg-cyan-500/30 text-cyan-200 border border-cyan-500/40 transition-all"
                  >
                    <Download className="w-3.5 h-3.5" /> Download .MD
                  </button>
                  <button
                    onClick={() => handleDownloadReport('html')}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-blue-500/20 hover:bg-blue-500/30 text-blue-200 border border-blue-500/40 transition-all"
                  >
                    <Download className="w-3.5 h-3.5" /> Download .HTML
                  </button>
                  <button
                    onClick={handlePrintReport}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-white/10 hover:bg-white/15 text-white border border-white/15 transition-all"
                  >
                    <Printer className="w-3.5 h-3.5" /> Print / Save PDF
                  </button>
                </div>
              </div>

              {/* Epistemic Evidence Legend & Provenance Timestamps */}
              <div className="p-4 bg-white/[0.02] border border-white/10 rounded-xl space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[11px] font-bold text-slate-300 uppercase tracking-wider">
                    Epistemic Separation Standard
                  </span>
                  {generated_report.generated_at && (
                    <span className="text-[10px] font-mono text-slate-400">
                      Generated UTC: {generated_report.generated_at}
                    </span>
                  )}
                </div>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-2 text-[11px]">
                  <div className="p-2.5 rounded-lg bg-sky-500/[0.07] border border-sky-500/25">
                    <span className="font-bold text-sky-300 block mb-0.5">FACTUAL DATA</span>
                    <span className="text-slate-300">Raw verified market quotes, SEC/Yahoo financials, article dates &amp; URLs.</span>
                  </div>
                  <div className="p-2.5 rounded-lg bg-violet-500/[0.07] border border-violet-500/25">
                    <span className="font-bold text-violet-300 block mb-0.5">CALCULATED METRICS</span>
                    <span className="text-slate-300">Deterministic formulas (P/E, ROE, SMA/EMA/RSI/MACD, Beta, Drawdown, Scores).</span>
                  </div>
                  <div className="p-2.5 rounded-lg bg-amber-500/[0.07] border border-amber-500/25">
                    <span className="font-bold text-amber-300 block mb-0.5">AI INTERPRETATION</span>
                    <span className="text-slate-300">AI-synthesized narratives, conflict resolutions, thesis &amp; forward outlook.</span>
                  </div>
                </div>
                {generated_report.agent_timestamps && Object.keys(generated_report.agent_timestamps).length > 0 && (
                  <div className="pt-2 border-t border-white/5 flex flex-wrap gap-2 text-[10px]">
                    {Object.entries(generated_report.agent_timestamps).map(([stage, ts]) => (
                      <span key={stage} className="px-2 py-0.5 rounded bg-white/5 border border-white/10 text-slate-300 font-mono">
                        {stage}: {ts}
                      </span>
                    ))}
                  </div>
                )}
              </div>

              {/* Executive Summary */}
              <div className="p-4 bg-white/[0.03] border border-white/10 rounded-xl space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <div className="text-xs font-bold text-cyan-300 uppercase tracking-wider">
                    Executive Summary
                  </div>
                  <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-500/15 text-amber-300 border border-amber-500/30">
                    AI INTERPRETATION
                  </span>
                </div>
                <p className="text-xs text-slate-200 leading-relaxed">
                  {generated_report.executive_summary}
                </p>
              </div>

              {/* Highlights & Key Risks */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="p-4 bg-emerald-500/[0.04] border border-emerald-500/20 rounded-xl space-y-2">
                  <div className="text-xs font-bold text-emerald-400 uppercase">Key Investment Highlights</div>
                  <ul className="space-y-1.5 text-xs text-slate-300">
                    {generated_report.key_highlights?.map((h, i) => (
                      <li key={i} className="flex items-start gap-2">
                        <span className="text-emerald-400">•</span>
                        <span>{h}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="p-4 bg-rose-500/[0.04] border border-rose-500/20 rounded-xl space-y-2">
                  <div className="text-xs font-bold text-rose-400 uppercase">Key Risks &amp; Watchpoints</div>
                  <ul className="space-y-1.5 text-xs text-slate-300">
                    {generated_report.key_risks?.map((rk, i) => (
                      <li key={i} className="flex items-start gap-2">
                        <span className="text-rose-400">•</span>
                        <span>{rk}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>

              {/* Structured Report Sections with Factual vs Calculated vs AI Interpretation */}
              <div className="space-y-4">
                {generated_report.sections
                  ?.filter((sec) => !['sources', 'limitations'].includes(sec.section_key))
                  .map((sec) => {
                    const hasTiers =
                      (sec.factual_data && sec.factual_data.length > 0) ||
                      (sec.calculated_metrics && sec.calculated_metrics.length > 0) ||
                      (sec.ai_interpretations && sec.ai_interpretations.length > 0);
                    return (
                      <div
                        key={sec.title}
                        className="p-4 bg-white/[0.02] border border-white/10 rounded-xl space-y-3"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <h5 className="text-xs font-bold text-cyan-300 uppercase tracking-wider">
                            {sec.title}
                          </h5>
                          {sec.availability_status === 'Unavailable' && (
                            <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-500/15 text-amber-300 border border-amber-500/30">
                              Unavailable
                            </span>
                          )}
                        </div>
                        {hasTiers ? (
                          <div className="space-y-2.5 text-xs">
                            {sec.factual_data && sec.factual_data.length > 0 && (
                              <div className="p-3 rounded-lg bg-sky-500/[0.05] border border-sky-500/20 space-y-1">
                                <div className="text-[10px] font-extrabold text-sky-300 uppercase tracking-wider">
                                  Factual Data
                                </div>
                                <ul className="space-y-1 text-slate-300">
                                  {sec.factual_data.map((fItem, i) => (
                                    <li key={i} className="flex items-start gap-2">
                                      <span className="text-sky-400">•</span>
                                      <span>{fItem}</span>
                                    </li>
                                  ))}
                                </ul>
                              </div>
                            )}
                            {sec.calculated_metrics && sec.calculated_metrics.length > 0 && (
                              <div className="p-3 rounded-lg bg-violet-500/[0.05] border border-violet-500/20 space-y-1">
                                <div className="text-[10px] font-extrabold text-violet-300 uppercase tracking-wider">
                                  Calculated Metrics
                                </div>
                                <ul className="space-y-1 text-slate-300">
                                  {sec.calculated_metrics.map((cItem, i) => (
                                    <li key={i} className="flex items-start gap-2">
                                      <span className="text-violet-400">•</span>
                                      <span>{cItem}</span>
                                    </li>
                                  ))}
                                </ul>
                              </div>
                            )}
                            {sec.ai_interpretations && sec.ai_interpretations.length > 0 && (
                              <div className="p-3 rounded-lg bg-amber-500/[0.05] border border-amber-500/20 space-y-1">
                                <div className="text-[10px] font-extrabold text-amber-300 uppercase tracking-wider">
                                  AI-Generated Interpretation
                                </div>
                                <ul className="space-y-1 text-slate-300">
                                  {sec.ai_interpretations.map((aItem, i) => (
                                    <li key={i} className="flex items-start gap-2">
                                      <span className="text-amber-400">•</span>
                                      <span>{aItem}</span>
                                    </li>
                                  ))}
                                </ul>
                              </div>
                            )}
                          </div>
                        ) : (
                          <p className="text-xs text-slate-300 leading-relaxed whitespace-pre-line">
                            {sec.content}
                          </p>
                        )}
                      </div>
                    );
                  })}
              </div>

              {/* Source Links & Timestamps */}
              <div className="p-4 bg-white/[0.03] border border-white/10 rounded-xl space-y-3">
                <div className="text-xs font-bold text-cyan-300 uppercase tracking-wider flex items-center gap-2">
                  <ExternalLink className="w-4 h-4" /> Supporting Source Links &amp; Timestamps ({generated_report.source_links?.length || 0})
                </div>
                {generated_report.source_links && generated_report.source_links.length > 0 ? (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                    {generated_report.source_links.map((sl, idx) => (
                      <a
                        key={idx}
                        href={sl.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="p-2.5 bg-white/[0.02] hover:bg-white/[0.05] border border-white/5 hover:border-cyan-500/30 rounded-lg flex items-start justify-between gap-2 transition-all group"
                      >
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                            <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-cyan-500/15 text-cyan-300">
                              {sl.category}
                            </span>
                            <span className="text-[10px] text-slate-400 truncate">{sl.source}</span>
                            {sl.published_at && (
                              <span className="text-[10px] text-slate-500 truncate">• Pub: {sl.published_at}</span>
                            )}
                            {sl.retrieved_at && (
                              <span className="text-[10px] text-slate-500 truncate">• Ret: {sl.retrieved_at.slice(0, 19)}</span>
                            )}
                          </div>
                          <div className="text-xs text-slate-200 group-hover:text-cyan-300 truncate font-medium">
                            {sl.title}
                          </div>
                        </div>
                        <ExternalLink className="w-3.5 h-3.5 text-slate-400 group-hover:text-cyan-300 flex-shrink-0 mt-1" />
                      </a>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-slate-500">No external links recorded.</p>
                )}
              </div>

              {/* Data Limitations & Caveats */}
              <div className="p-4 bg-amber-500/[0.04] border border-amber-500/20 rounded-xl space-y-2">
                <div className="text-xs font-bold text-amber-300 uppercase tracking-wider flex items-center gap-2">
                  <AlertCircle className="w-4 h-4" /> Data Limitations &amp; Methodology Caveats ({generated_report.data_limitations?.length || 0})
                </div>
                <ul className="space-y-1.5 text-xs text-slate-300">
                  {generated_report.data_limitations?.map((lim, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <span className="text-amber-400 mt-0.5">•</span>
                      <span>{lim}</span>
                    </li>
                  ))}
                </ul>
              </div>

              {/* Disclaimer */}
              <div className="p-3 bg-white/[0.02] border border-white/5 rounded-lg text-[11px] text-slate-500">
                {generated_report.disclaimer}
              </div>
            </>
          ) : (
            <p className="text-xs text-slate-400">Generated report unavailable.</p>
          )}
        </div>
      )}
    </div>
  );
};

export default MultiAgentHub;
