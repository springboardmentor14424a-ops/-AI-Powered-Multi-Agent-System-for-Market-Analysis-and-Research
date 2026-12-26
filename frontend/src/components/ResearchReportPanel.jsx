import React, { useState } from 'react';
import {
  FileText,
  Download,
  ExternalLink,
  AlertTriangle,
  Info,
  RefreshCw,
  Filter,
  Sparkles,
  CheckCircle2,
  Calendar
} from 'lucide-react';
import { marketApi } from '../services/api';

const EPISTEMIC_META = {
  FACTUAL_DATA: {
    label: 'FACTUAL DATA',
    badge: 'bg-blue-50 text-blue-800 border-blue-200',
  },
  CALCULATED_METRIC: {
    label: 'CALCULATED METRIC',
    badge: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  },
  AI_INTERPRETATION: {
    label: 'AI INTERPRETATION',
    badge: 'bg-violet-50 text-violet-800 border-violet-200',
  },
};

function EpistemicBadge({ category }) {
  const meta = EPISTEMIC_META[category] || EPISTEMIC_META.AI_INTERPRETATION;
  return (
    <span className={`inline-block px-2 py-0.5 rounded-full text-[10px] font-mono font-bold border whitespace-nowrap ${meta.badge}`}>
      {meta.label}
    </span>
  );
}

export default function ResearchReportPanel({ data, isLoading }) {
  const [epistemicFilter, setEpistemicFilter] = useState('ALL');
  const [downloadingFmt, setDownloadingFmt] = useState('');
  const [dlError, setDlError] = useState('');

  if (isLoading) {
    return (
      <div className="glass-panel rounded-3xl p-8 bg-white border border-[#8DB9F0]/30 text-center text-xs text-slate-500 font-mono">
        Assembling structured multi-agent research report (facts, calculated metrics, AI interpretations, sources)...
      </div>
    );
  }

  if (!data) {
    return (
      <div className="glass-panel rounded-3xl p-8 bg-white border border-[#8DB9F0]/30 text-center text-xs text-slate-500">
        No structured research report available yet for this ticker.
      </div>
    );
  }

  const handleDownload = async (format) => {
    setDownloadingFmt(format);
    setDlError('');
    try {
      await marketApi.exportReportFile({
        ticker: data.ticker,
        market: data.market,
        period: data.period,
        format,
      });
    } catch (err) {
      setDlError(err.message || `Failed to download ${format.toUpperCase()} report.`);
    } finally {
      setDownloadingFmt('');
    }
  };

  const ev = data.executive_verdict || {};
  const sections = data.sections || {};
  const conflicts = data.conflicting_findings || [];
  const sources = data.supporting_sources || [];
  const limitations = data.data_limitations_and_uncertainty || [];
  const orch = data.orchestration_summary || {};

  const sectionOrder = [
    'company_overview',
    'fundamental_analysis',
    'technical_analysis',
    'news_and_sentiment',
    'risk_assessment',
  ];

  const filterItems = (items = []) => {
    if (epistemicFilter === 'ALL') return items;
    return items.filter((it) => it.category === epistemicFilter);
  };

  return (
    <div className="space-y-6">
      {/* Report Header & Download Controls */}
      <div className="glass-panel rounded-3xl p-6 bg-gradient-to-r from-[#f0f6fd] via-white to-[#f4f3fb] border border-[#adcff6] shadow-md space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-4 border-b border-slate-200/70">
          <div>
            <div className="flex flex-wrap items-center gap-2 text-xs font-mono font-bold text-[#1e3a8a] mb-1.5">
              <FileText className="w-4 h-4 text-[#3575cb]" />
              <span>Module 8: AI-Powered Research Report Generation</span>
              <span className="px-2.5 py-0.5 rounded-full bg-white border border-slate-200 text-slate-700">
                {orch.engine || 'LangGraph Supervisor'} · {orch.completed_agents_count ?? 0}/{orch.total_planned_agents ?? 4} Agents
              </span>
            </div>
            <h3 className="text-xl font-extrabold text-slate-900">{data.report_title}</h3>
            <p className="text-[11px] font-mono text-slate-500 mt-1 flex flex-wrap items-center gap-3">
              <span>{data.ticker} · {data.market} · {data.period}</span>
              <span className="inline-flex items-center space-x-1">
                <Calendar className="w-3 h-3" />
                <span>Generated: {data.generated_at}</span>
              </span>
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 shrink-0">
            <button
              onClick={() => handleDownload('pdf')}
              disabled={downloadingFmt !== ''}
              className="px-4 py-2.5 rounded-2xl bg-gradient-to-r from-[#F5B69E] to-[#ea9e80] hover:from-[#f0a68d] hover:to-[#df8b6b] disabled:opacity-50 text-slate-900 font-extrabold text-xs shadow-md flex items-center space-x-1.5"
            >
              {downloadingFmt === 'pdf' ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5" />}
              <span>Download PDF (.pdf)</span>
            </button>

            <button
              onClick={() => handleDownload('markdown')}
              disabled={downloadingFmt !== ''}
              className="px-4 py-2.5 rounded-2xl bg-white hover:bg-slate-50 border border-slate-300 disabled:opacity-50 text-slate-800 font-extrabold text-xs shadow-xs flex items-center space-x-1.5"
            >
              {downloadingFmt === 'markdown' ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5" />}
              <span>Download Markdown (.md)</span>
            </button>
          </div>
        </div>

        {dlError && (
          <div className="p-3 rounded-2xl bg-rose-50 border border-rose-200 text-xs text-rose-700 font-semibold">
            {dlError}
          </div>
        )}

        {/* Epistemic Legend & Interactive Filter */}
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2 text-[11px]">
            <span className="font-mono font-bold text-slate-500 uppercase mr-1">Distinction Legend:</span>
            <span className="px-2.5 py-0.5 rounded-full bg-blue-50 text-blue-800 border border-blue-200 font-mono font-bold">
              FACTUAL DATA
            </span>
            <span className="px-2.5 py-0.5 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200 font-mono font-bold">
              CALCULATED METRIC
            </span>
            <span className="px-2.5 py-0.5 rounded-full bg-violet-50 text-violet-800 border border-violet-200 font-mono font-bold">
              AI INTERPRETATION
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-mono">
            <Filter className="w-3.5 h-3.5 text-slate-400 mr-1" />
            {[
              { id: 'ALL', label: 'All' },
              { id: 'FACTUAL_DATA', label: 'Facts' },
              { id: 'CALCULATED_METRIC', label: 'Calculated' },
              { id: 'AI_INTERPRETATION', label: 'AI Notes' },
            ].map((f) => (
              <button
                key={f.id}
                onClick={() => setEpistemicFilter(f.id)}
                className={`px-2.5 py-1 rounded-lg border transition-all ${
                  epistemicFilter === f.id
                    ? 'bg-slate-900 text-white border-slate-900 font-bold'
                    : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-100'
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Executive Verdict */}
      <div className="glass-panel rounded-3xl p-6 bg-white border border-[#E9E8F8] shadow-sm space-y-3">
        <div className="flex items-center space-x-2 text-xs font-extrabold uppercase tracking-wider text-slate-800">
          <Sparkles className="w-4 h-4 text-[#be6543]" />
          <span>Executive Verdict</span>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          {['recommendation', 'confidence_score', 'target_price'].map((k) => {
            const entry = ev[k];
            if (!entry) return null;
            return (
              <div key={k} className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200 space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-bold text-slate-600">{entry.label}</span>
                  <EpistemicBadge category={entry.category} />
                </div>
                <p className="text-sm font-extrabold font-mono text-slate-900">{entry.value}</p>
              </div>
            );
          })}
        </div>
        {ev.executive_summary && (
          <div className="p-3.5 rounded-2xl bg-violet-50/60 border border-violet-200 text-xs text-slate-700 leading-relaxed space-y-1">
            <EpistemicBadge category={ev.executive_summary.category} />
            <p>{ev.executive_summary.value}</p>
          </div>
        )}
      </div>

      {/* Sections 1 - 5 */}
      {sectionOrder.map((secKey) => {
        const sec = sections[secKey];
        if (!sec) return null;
        const rows = filterItems(sec.items);
        return (
          <div key={secKey} className="glass-panel rounded-3xl p-6 bg-white border border-slate-200 shadow-sm space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-100">
              <h4 className="text-sm font-extrabold text-slate-900">{sec.section_title}</h4>
              {sec.available === false && (
                <span className="px-2.5 py-0.5 rounded-full text-[10px] font-mono font-bold bg-rose-100 text-rose-800 border border-rose-200">
                  Unavailable (No Fabricated Data)
                </span>
              )}
            </div>

            {rows.length === 0 ? (
              <p className="text-xs text-slate-400 font-mono">
                No entries in this section match the '{epistemicFilter}' filter.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 text-[10px] font-mono uppercase text-slate-400 text-left">
                      <th className="py-2 pr-3 w-40">Classification</th>
                      <th className="py-2 pr-3 w-52">Field / Metric</th>
                      <th className="py-2">Value / Interpretation</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {rows.map((item, idx) => (
                      <tr key={idx} className="align-top hover:bg-slate-50/70">
                        <td className="py-2.5 pr-3">
                          <EpistemicBadge category={item.category} />
                        </td>
                        <td className="py-2.5 pr-3 font-bold text-slate-800">{item.label}</td>
                        <td className="py-2.5 text-slate-700 leading-relaxed">
                          {item.value}
                          {item.source && (
                            <span className="block text-[10px] font-mono text-slate-400 mt-0.5">
                              Source: {item.source}
                            </span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {/* Scenario Table for Section 5 */}
            {secKey === 'risk_assessment' && sec.scenarios?.length > 0 && (
              <div className="pt-2">
                <p className="text-[11px] font-mono font-bold text-slate-500 uppercase mb-2">
                  Alternative Scenarios <EpistemicBadge category="AI_INTERPRETATION" />
                </p>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                  {sec.scenarios.map((sc, i) => (
                    <div key={i} className="p-3 rounded-2xl bg-slate-50 border border-slate-200 text-xs space-y-1">
                      <div className="flex justify-between font-bold text-slate-900">
                        <span>{sc.scenario}</span>
                        <span className="font-mono text-[11px] text-slate-500">{sc.probability_pct}%</span>
                      </div>
                      <p className="font-mono font-extrabold text-sm text-slate-900">
                        {sc.target_display}{' '}
                        <span className={sc.implied_return?.startsWith('+') ? 'text-emerald-700 text-xs' : 'text-rose-700 text-xs'}>
                          ({sc.implied_return})
                        </span>
                      </p>
                      <p className="text-[11px] text-slate-600">{sc.drivers}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        );
      })}

      {/* Section 6: Conflicting Findings */}
      <div className={`rounded-3xl p-5 border shadow-sm space-y-3 ${
        conflicts.length > 0 ? 'bg-amber-50/70 border-amber-200' : 'bg-emerald-50/60 border-emerald-200'
      }`}>
        <div className="flex items-center justify-between">
          <div className="flex items-center space-x-2 text-sm font-extrabold text-slate-900">
            {conflicts.length > 0 ? (
              <AlertTriangle className="w-4 h-4 text-amber-600" />
            ) : (
              <CheckCircle2 className="w-4 h-4 text-emerald-600" />
            )}
            <span>6. Conflicting Findings ({conflicts.length})</span>
          </div>
          <EpistemicBadge category="AI_INTERPRETATION" />
        </div>
        {conflicts.length === 0 ? (
          <p className="text-xs text-emerald-800">No material conflicts detected across agents.</p>
        ) : (
          <div className="space-y-2">
            {conflicts.map((c, idx) => (
              <div key={idx} className="p-3 rounded-2xl bg-white/95 border border-amber-200 text-xs">
                <p className="font-bold text-slate-900">
                  {c.title} <span className="font-mono text-[10px] text-amber-700">({c.severity})</span>
                </p>
                <p className="text-[11px] text-slate-600 mt-0.5">{c.description}</p>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Section 7: Supporting Source Links & Timestamps */}
      <div className="glass-panel rounded-3xl p-6 bg-white border border-slate-200 shadow-sm space-y-3">
        <div className="flex items-center justify-between">
          <h4 className="text-sm font-extrabold text-slate-900">
            7. Supporting Source Links and Timestamps ({sources.length})
          </h4>
          <EpistemicBadge category="FACTUAL_DATA" />
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-[10px] font-mono uppercase text-slate-400 text-left">
                <th className="py-2 pr-3">Type</th>
                <th className="py-2 pr-3">Title & Source</th>
                <th className="py-2 pr-3">Timestamp (UTC)</th>
                <th className="py-2 text-right">Link</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {sources.map((s, idx) => (
                <tr key={idx} className="hover:bg-slate-50">
                  <td className="py-2 pr-3 font-mono text-[11px] text-slate-600">{s.type}</td>
                  <td className="py-2 pr-3">
                    <span className="font-bold text-slate-800">{s.title}</span>
                    <span className="block text-[10px] font-mono text-slate-400">{s.source_name}</span>
                  </td>
                  <td className="py-2 pr-3 font-mono text-[11px] text-slate-500">{s.timestamp}</td>
                  <td className="py-2 text-right">
                    {s.url ? (
                      <a
                        href={s.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center space-x-1 text-[#3575cb] hover:underline font-bold"
                      >
                        <span>Open</span>
                        <ExternalLink className="w-3 h-3" />
                      </a>
                    ) : (
                      <span className="text-slate-400">N/A</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Section 8: Data Limitations and Uncertainty */}
      <div className="glass-panel rounded-3xl p-6 bg-slate-50 border border-slate-200 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center space-x-2 text-sm font-extrabold text-slate-900">
            <Info className="w-4 h-4 text-slate-600" />
            <span>8. Data Limitations and Uncertainty</span>
          </div>
          <EpistemicBadge category="AI_INTERPRETATION" />
        </div>
        <ul className="space-y-1.5 text-xs text-slate-600 list-disc pl-5">
          {limitations.map((lim, i) => (
            <li key={i} className="leading-relaxed">{lim}</li>
          ))}
        </ul>
      </div>
    </div>
  );
}
