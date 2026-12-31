import React, { useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Download,
  ExternalLink,
  FileText,
  Loader2,
  XCircle,
} from 'lucide-react';
import type {
  AgentName,
  AgentStatus,
  AgentStructuredOutput,
  ConsolidatedReport,
  TaskStatus,
} from '../types/stockpilot.ts';
import { downloadExportedReportApi } from '../lib/apiClient.ts';
import { downloadMarkdownReport, downloadPdfReport } from '../utils/reportExport.ts';
import { StockCharts } from './StockCharts.tsx';

interface ResearchWorkspaceViewProps {
  activeTaskId: string | null;
  taskStatus: TaskStatus | null;
  agentStatuses: Record<AgentName | 'report', AgentStatus>;
  events: Array<{ timestamp: string; message: string }>;
  errorSummary: string;
  report: ConsolidatedReport | null;
  onCancelTask: () => void;
  onBackToDashboard: () => void;
}

const AGENT_LABELS: Array<{ key: AgentName | 'report'; label: string }> = [
  { key: 'fundamental', label: 'Fundamental Agent' },
  { key: 'technical', label: 'Technical Agent' },
  { key: 'news', label: 'News & Sentiment Agent' },
  { key: 'risk', label: 'Risk Analysis Agent' },
  { key: 'report', label: 'Report Generator' },
];

function StatusIcon({ status }: { status: AgentStatus }) {
  if (status === 'completed') return <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400 shrink-0" />;
  if (status === 'running') return <Loader2 className="w-4 h-4 text-teal-600 dark:text-teal-400 animate-spin shrink-0" />;
  if (status === 'failed') return <XCircle className="w-4 h-4 text-rose-600 dark:text-rose-400 shrink-0" />;
  if (status === 'unavailable') return <AlertTriangle className="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0" />;
  return <Clock className="w-4 h-4 text-slate-400 shrink-0" />;
}

function AgentFindingsBlock({ agent }: { agent: AgentStructuredOutput }) {
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500 dark:text-slate-400">
        <span>
          Status:{' '}
          <strong className="text-slate-900 dark:text-slate-100 uppercase">{agent.status}</strong>
          {agent.trendBias ? ` · Assessment: ${agent.trendBias}` : ''}
        </span>
        <span className="font-mono tabular-nums">
          Duration: {agent.durationMs}ms · Retries: {agent.retryCount}
        </span>
      </div>

      <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed">{agent.summary}</p>

      {agent.metrics.length > 0 && (
        <div className="overflow-x-auto border border-slate-200 dark:border-slate-800 rounded-lg">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 dark:bg-slate-950 text-slate-500 dark:text-slate-400 border-b border-slate-200 dark:border-slate-800">
              <tr>
                <th className="py-2.5 px-3 font-medium">Metric</th>
                <th className="py-2.5 px-3 font-medium text-right">Value</th>
                <th className="py-2.5 px-3 font-medium">State</th>
                <th className="py-2.5 px-3 font-medium">Deterministic Formula</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {agent.metrics.map((m) => (
                <tr key={m.name}>
                  <td className="py-2.5 px-3 font-medium text-slate-900 dark:text-slate-100">
                    {m.name}
                  </td>
                  <td className="py-2.5 px-3 text-right font-mono tabular-nums font-medium text-slate-900 dark:text-slate-100">
                    {m.formatted}
                  </td>
                  <td className="py-2.5 px-3">
                    <span
                      className={
                        m.status === 'computed'
                          ? 'text-emerald-600 dark:text-emerald-400'
                          : 'text-amber-600 dark:text-amber-400'
                      }
                    >
                      {m.status}
                    </span>
                  </td>
                  <td className="py-2.5 px-3 font-mono text-slate-500 dark:text-slate-400">
                    {m.formula}
                    {m.reason ? ` — ${m.reason}` : ''}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {(agent.positiveFactors.length > 0 || agent.negativeFactors.length > 0) && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="p-4 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg space-y-2">
            <div className="text-xs font-semibold text-emerald-700 dark:text-emerald-400">
              Supportive Factors
            </div>
            {agent.positiveFactors.length === 0 ? (
              <p className="text-xs text-slate-500">None identified.</p>
            ) : (
              <ul className="space-y-1.5 text-xs text-slate-700 dark:text-slate-300 list-disc pl-4">
                {agent.positiveFactors.map((item, i) => (
                  <li key={i}>{item}</li>
                ))}
              </ul>
            )}
          </div>
          <div className="p-4 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg space-y-2">
            <div className="text-xs font-semibold text-rose-700 dark:text-rose-400">
              Cautionary &amp; Risk Factors
            </div>
            {agent.negativeFactors.length === 0 ? (
              <p className="text-xs text-slate-500">None identified.</p>
            ) : (
              <ul className="space-y-1.5 text-xs text-slate-700 dark:text-slate-300 list-disc pl-4">
                {agent.negativeFactors.map((item, i) => (
                  <li key={i}>{item}</li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}

      {agent.findings.length > 0 && (
        <div className="space-y-2">
          <h4 className="text-xs font-semibold text-slate-700 dark:text-slate-300">
            Evidence-Tagged Claims
          </h4>
          <div className="divide-y divide-slate-200 dark:divide-slate-800 border border-slate-200 dark:border-slate-800 rounded-lg">
            {agent.findings.map((f) => (
              <div key={f.id} className="p-3 text-xs space-y-1">
                <div className="flex flex-wrap items-center gap-2 text-slate-500 dark:text-slate-400 font-mono">
                  <span className="text-teal-700 dark:text-teal-400 font-semibold">
                    {f.claimType}
                  </span>
                  <span>·</span>
                  <span>{f.evidenceRef}</span>
                  {f.timestamp && (
                    <>
                      <span>·</span>
                      <span>{f.timestamp}</span>
                    </>
                  )}
                </div>
                <p className="text-slate-800 dark:text-slate-200">{f.statement}</p>
                {f.sourceUrl && /^https?:\/\//i.test(f.sourceUrl) && (
                  <a
                    href={f.sourceUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 text-teal-700 dark:text-teal-400 hover:underline"
                  >
                    <span>Source Link</span>
                    <ExternalLink className="w-3 h-3" />
                  </a>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {(agent.dataGaps.length > 0 || agent.limitations.length > 0) && (
        <div className="p-3.5 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg text-xs text-slate-600 dark:text-slate-400 space-y-1">
          {agent.dataGaps.map((g, i) => (
            <div key={`gap-${i}`}>Data gap: {g}</div>
          ))}
          {agent.limitations.map((l, i) => (
            <div key={`lim-${i}`}>Limitation: {l}</div>
          ))}
        </div>
      )}
    </div>
  );
}

export const ResearchWorkspaceView: React.FC<ResearchWorkspaceViewProps> = ({
  activeTaskId,
  taskStatus,
  agentStatuses,
  events,
  errorSummary,
  report,
  onCancelTask,
  onBackToDashboard,
}) => {
  const [sectionTab, setSectionTab] = useState<
    'overview' | 'charts' | 'fundamental' | 'news' | 'risk' | 'sources'
  >('overview');

  if (!activeTaskId && !report) {
    return (
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-10 text-center space-y-3">
        <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
          No Active Research Task
        </h2>
        <p className="text-xs text-slate-500 dark:text-slate-400 max-w-md mx-auto">
          Launch a multi-agent research task from the Dashboard or open a saved report from History.
        </p>
        <button
          type="button"
          onClick={onBackToDashboard}
          className="px-4 py-2 text-xs font-medium text-white bg-teal-700 hover:bg-teal-800 rounded-lg transition-colors"
        >
          Go to Dashboard
        </button>
      </div>
    );
  }

  const isRunning = taskStatus === 'queued' || taskStatus === 'running';

  return (
    <div className="space-y-6">
      {/* Live Supervisor Execution Tracker */}
      {activeTaskId && (
        <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="text-xs text-slate-500 dark:text-slate-400 font-mono">
                Task: {activeTaskId} · Status:{' '}
                <span className="font-semibold text-slate-900 dark:text-slate-100 uppercase">
                  {taskStatus ?? 'queued'}
                </span>
              </div>
              <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100 mt-0.5">
                Supervisor &amp; Specialist Agent Execution
              </h2>
            </div>

            {isRunning && (
              <button
                type="button"
                onClick={onCancelTask}
                className="px-3 py-1.5 text-xs font-medium text-rose-700 dark:text-rose-300 border border-rose-200 dark:border-rose-800 hover:bg-rose-50 dark:hover:bg-rose-950/40 rounded-lg whitespace-nowrap"
              >
                Cancel Task
              </button>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            {AGENT_LABELS.map((item) => {
              const st = agentStatuses[item.key] ?? 'pending';
              return (
                <div
                  key={item.key}
                  className="p-3 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg flex items-center justify-between gap-2"
                >
                  <div className="min-w-0">
                    <div className="text-xs font-medium text-slate-900 dark:text-slate-100 truncate">
                      {item.label}
                    </div>
                    <div className="text-[11px] font-mono text-slate-500 dark:text-slate-400">
                      {st}
                    </div>
                  </div>
                  <StatusIcon status={st} />
                </div>
              );
            })}
          </div>

          {errorSummary && (
            <div className="p-3 text-xs text-rose-700 dark:text-rose-300 bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-900 rounded-lg">
              {errorSummary}
            </div>
          )}

          {events.length > 0 && isRunning && (
            <div className="p-3 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg max-h-36 overflow-y-auto space-y-1 text-xs font-mono text-slate-600 dark:text-slate-400">
              {events.map((ev, idx) => (
                <div key={idx}>
                  <span className="text-slate-400">{ev.timestamp.slice(11, 19)}</span> · {ev.message}
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* Consolidated Report View */}
      {report && (
        <section className="space-y-6">
          {/* Report Header & Export Bar */}
          <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="space-y-1">
                <div className="text-xs font-mono text-slate-500 dark:text-slate-400">
                  {report.instrument.exchange}:{report.instrument.ticker} ·{' '}
                  {report.instrument.currency} · Period: {report.period} · Mode:{' '}
                  {report.dataSourceMode.toUpperCase()} · Version v{report.version} (
                  {report.status.toUpperCase()})
                </div>
                <h1 className="font-display text-xl sm:text-2xl font-bold text-slate-900 dark:text-slate-100">
                  {report.title}
                </h1>
                <div className="text-xs text-slate-500 dark:text-slate-400 font-mono">
                  Generated: {report.generatedAt} · Coverage: {report.historicalPriceSummary.dateFrom}{' '}
                  to {report.historicalPriceSummary.dateTo} ({report.historicalPriceSummary.observations}{' '}
                  sessions) · Provider: {report.validationSummary.provider}
                </div>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={() => {
                    const taskOrReport = activeTaskId ?? report.taskId;
                    const fname = `StockPilot_${report.instrument.exchange}_${report.instrument.ticker}_v${report.version}.md`;
                    void downloadExportedReportApi(taskOrReport, 'md', fname).then((ok) => {
                      if (!ok) downloadMarkdownReport(report);
                    });
                  }}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium text-slate-700 dark:text-slate-200 border border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-800 rounded-lg whitespace-nowrap"
                >
                  <FileText className="w-3.5 h-3.5" />
                  <span>Export Markdown</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    const taskOrReport = activeTaskId ?? report.taskId;
                    const fname = `StockPilot_${report.instrument.exchange}_${report.instrument.ticker}_v${report.version}.pdf`;
                    void downloadExportedReportApi(taskOrReport, 'pdf', fname).then((ok) => {
                      if (!ok) downloadPdfReport(report);
                    });
                  }}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium text-white bg-teal-700 hover:bg-teal-800 rounded-lg whitespace-nowrap"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>Export PDF</span>
                </button>
              </div>
            </div>

            {report.dataSourceMode === 'demo' && (
              <div className="p-3 text-xs text-amber-800 dark:text-amber-300 bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-900 rounded-lg">
                Offline Demo Mode: Price history, financial statements, and news items below are
                synthetic sample fixtures for verification and educational demonstration only.
              </div>
            )}

            {/* Price KPI Strip */}
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 pt-2 border-t border-slate-200 dark:border-slate-800">
              <div>
                <div className="text-xs text-slate-500 dark:text-slate-400">Latest Close</div>
                <div className="text-base font-semibold font-mono tabular-nums text-slate-900 dark:text-slate-100">
                  {report.historicalPriceSummary.latestClose ?? 'N/A'} {report.instrument.currency}
                </div>
              </div>
              <div>
                <div className="text-xs text-slate-500 dark:text-slate-400">Period Return</div>
                <div
                  className={`text-base font-semibold font-mono tabular-nums ${
                    (report.historicalPriceSummary.periodReturnPct ?? 0) >= 0
                      ? 'text-emerald-600 dark:text-emerald-400'
                      : 'text-rose-600 dark:text-rose-400'
                  }`}
                >
                  {report.historicalPriceSummary.periodReturnPct !== null
                    ? `${report.historicalPriceSummary.periodReturnPct >= 0 ? '+' : ''}${report.historicalPriceSummary.periodReturnPct}%`
                    : 'N/A'}
                </div>
              </div>
              <div>
                <div className="text-xs text-slate-500 dark:text-slate-400">Period High</div>
                <div className="text-base font-semibold font-mono tabular-nums text-slate-900 dark:text-slate-100">
                  {report.historicalPriceSummary.periodHigh ?? 'N/A'}
                </div>
              </div>
              <div>
                <div className="text-xs text-slate-500 dark:text-slate-400">Period Low</div>
                <div className="text-base font-semibold font-mono tabular-nums text-slate-900 dark:text-slate-100">
                  {report.historicalPriceSummary.periodLow ?? 'N/A'}
                </div>
              </div>
              <div>
                <div className="text-xs text-slate-500 dark:text-slate-400">Avg Daily Volume</div>
                <div className="text-base font-semibold font-mono tabular-nums text-slate-900 dark:text-slate-100">
                  {report.historicalPriceSummary.avgDailyVolume?.toLocaleString('en-US') ?? 'N/A'}
                </div>
              </div>
            </div>
          </div>

          {/* Section Navigation Tabs */}
          <div className="flex flex-wrap items-center gap-1 p-1 bg-slate-100 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg">
            {(
              [
                ['overview', 'Overview & Synthesis'],
                ['charts', 'Charts & Technicals'],
                ['fundamental', 'Fundamentals'],
                ['news', 'News & Sentiment'],
                ['risk', 'Risk & Conflicts'],
                ['sources', 'Sources & Methodology'],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => setSectionTab(key)}
                className={`px-3.5 py-2 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 ${
                  sectionTab === key
                    ? 'bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 shadow-sm'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100'
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {/* Tab Contents */}
          {sectionTab === 'overview' && (
            <div className="space-y-6">
              <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-4">
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  Executive Synthesis
                </h3>
                <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed">
                  {report.executiveSummary}
                </p>

                <div className="pt-4 border-t border-slate-200 dark:border-slate-800 grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
                  <div className="p-4 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg space-y-1.5">
                    <div className="font-semibold text-emerald-700 dark:text-emerald-400">
                      Constructive Scenario
                    </div>
                    <p className="text-slate-600 dark:text-slate-400 leading-relaxed">
                      {report.scenarios.bull}
                    </p>
                  </div>
                  <div className="p-4 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg space-y-1.5">
                    <div className="font-semibold text-slate-900 dark:text-slate-100">
                      Baseline Scenario
                    </div>
                    <p className="text-slate-600 dark:text-slate-400 leading-relaxed">
                      {report.scenarios.base}
                    </p>
                  </div>
                  <div className="p-4 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg space-y-1.5">
                    <div className="font-semibold text-rose-700 dark:text-rose-400">
                      Downside Scenario
                    </div>
                    <p className="text-slate-600 dark:text-slate-400 leading-relaxed">
                      {report.scenarios.bear}
                    </p>
                  </div>
                </div>
              </div>

              <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-3">
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  Company Profile
                </h3>
                <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed">
                  {report.companyOverview.summary}
                </p>
                <div className="text-xs text-slate-500 dark:text-slate-400 font-mono">
                  Sector: {report.companyOverview.sector ?? 'Unavailable'} · Industry:{' '}
                  {report.companyOverview.industry ?? 'Unavailable'} · Market Cap:{' '}
                  {report.companyOverview.marketCapFormatted} · Provenance:{' '}
                  {report.companyOverview.provenanceNote}
                </div>
              </div>

              <StockCharts
                instrument={report.instrument}
                period={report.period}
                series={report.priceSeries}
              />
            </div>
          )}

          {sectionTab === 'charts' && (
            <div className="space-y-6">
              <StockCharts
                instrument={report.instrument}
                period={report.period}
                series={report.priceSeries}
              />

              <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6">
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100 mb-4">
                  Technical Analysis Agent Findings
                </h3>
                <AgentFindingsBlock agent={report.technicalSection} />
              </div>

              {report.technicalSection.mlBaseline && (
                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-3">
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                    Walk-Forward Statistical Baseline (Time-Ordered Evaluation)
                  </h3>
                  {report.technicalSection.mlBaseline.status === 'executed' ? (
                    <div className="space-y-3 text-xs">
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 p-3.5 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg font-mono tabular-nums">
                        <div>
                          <div className="text-slate-500">Train / Test</div>
                          <div className="font-semibold text-slate-900 dark:text-slate-100">
                            {report.technicalSection.mlBaseline.trainSamples} /{' '}
                            {report.technicalSection.mlBaseline.testSamples}
                          </div>
                        </div>
                        <div>
                          <div className="text-slate-500">Test Accuracy</div>
                          <div className="font-semibold text-slate-900 dark:text-slate-100">
                            {report.technicalSection.mlBaseline.accuracy}%
                          </div>
                        </div>
                        <div>
                          <div className="text-slate-500">Majority Baseline</div>
                          <div className="font-semibold text-slate-900 dark:text-slate-100">
                            {report.technicalSection.mlBaseline.baselineUpRate}%
                          </div>
                        </div>
                        <div>
                          <div className="text-slate-500">Precision / Recall</div>
                          <div className="font-semibold text-slate-900 dark:text-slate-100">
                            {report.technicalSection.mlBaseline.precision}% /{' '}
                            {report.technicalSection.mlBaseline.recall}%
                          </div>
                        </div>
                      </div>
                      <p className="text-slate-600 dark:text-slate-400">
                        {report.technicalSection.mlBaseline.nonPredictiveNotice}
                      </p>
                    </div>
                  ) : (
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      Unavailable: {report.technicalSection.mlBaseline.reason}
                    </p>
                  )}
                </div>
              )}
            </div>
          )}

          {sectionTab === 'fundamental' && (
            <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6">
              <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100 mb-4">
                Fundamental Analysis Agent Findings
              </h3>
              <AgentFindingsBlock agent={report.fundamentalSection} />
            </div>
          )}

          {sectionTab === 'news' && (
            <div className="space-y-6">
              <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6">
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100 mb-4">
                  News &amp; Sentiment Agent Summary
                </h3>
                <AgentFindingsBlock agent={report.newsSection} />
              </div>

              {report.newsSection.newsItems && report.newsSection.newsItems.length > 0 && (
                <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-4">
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                    Retrieved Source Articles ({report.newsSection.newsItems.length})
                  </h3>
                  <div className="divide-y divide-slate-200 dark:divide-slate-800">
                    {report.newsSection.newsItems.map((item) => (
                      <div key={item.id} className="py-3.5 space-y-1.5">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <a
                            href={item.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-sm font-medium text-teal-700 dark:text-teal-400 hover:underline inline-flex items-center gap-1"
                          >
                            <span>{item.headline}</span>
                            <ExternalLink className="w-3.5 h-3.5 shrink-0" />
                          </a>
                          <span
                            className={`text-xs font-mono font-medium uppercase ${
                              item.sentiment === 'positive'
                                ? 'text-emerald-600 dark:text-emerald-400'
                                : item.sentiment === 'negative'
                                  ? 'text-rose-600 dark:text-rose-400'
                                  : 'text-slate-600 dark:text-slate-400'
                            }`}
                          >
                            {item.sentiment}
                          </span>
                        </div>
                        <div className="text-xs text-slate-500 dark:text-slate-400 font-mono">
                          {item.publisher} · Published: {item.publishedAt ?? 'Unknown'} · Retrieved:{' '}
                          {item.retrievedAt}
                        </div>
                        <p className="text-xs text-slate-600 dark:text-slate-300">
                          {item.rationale}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {sectionTab === 'risk' && (
            <div className="space-y-6">
              <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-4">
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  Cross-Agent Conflicts &amp; Disagreements ({report.conflicts.length})
                </h3>
                {report.conflicts.length === 0 ? (
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    No material cross-agent contradictions detected across completed agents.
                  </p>
                ) : (
                  <div className="space-y-3">
                    {report.conflicts.map((c) => (
                      <div
                        key={c.id}
                        className="p-4 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg space-y-1.5"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-sm font-medium text-slate-900 dark:text-slate-100">
                            {c.title}
                          </span>
                          <span className="text-xs font-mono uppercase text-amber-600 dark:text-amber-400">
                            {c.severity} severity
                          </span>
                        </div>
                        <p className="text-xs text-slate-600 dark:text-slate-400">
                          {c.description}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6">
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100 mb-4">
                  Risk Analysis Agent Findings
                </h3>
                <AgentFindingsBlock agent={report.riskSection} />
              </div>
            </div>
          )}

          {sectionTab === 'sources' && (
            <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-6">
              <div className="space-y-2">
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  Sources &amp; Data Freshness
                </h3>
                <div className="divide-y divide-slate-200 dark:divide-slate-800 border border-slate-200 dark:border-slate-800 rounded-lg">
                  {report.sources.map((s, idx) => (
                    <div key={idx} className="p-3 text-xs space-y-1">
                      <div className="font-medium text-slate-900 dark:text-slate-100">
                        {s.url ? (
                          <a
                            href={s.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-teal-700 dark:text-teal-400 hover:underline inline-flex items-center gap-1"
                          >
                            <span>{s.title}</span>
                            <ExternalLink className="w-3 h-3" />
                          </a>
                        ) : (
                          s.title
                        )}
                      </div>
                      <div className="font-mono text-slate-500 dark:text-slate-400">
                        Provider: {s.provider} · Type: {s.sourceType} · Retrieved: {s.retrievedAt}
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="space-y-2">
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  Missing Information &amp; Limitations
                </h3>
                <ul className="list-disc pl-5 text-xs text-slate-600 dark:text-slate-400 space-y-1">
                  {report.missingInformation.map((m, i) => (
                    <li key={`m-${i}`}>Missing: {m}</li>
                  ))}
                  {report.uncertaintyAndLimitations.map((l, i) => (
                    <li key={`l-${i}`}>{l}</li>
                  ))}
                </ul>
              </div>

              <div className="space-y-2">
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  Methodology &amp; Disclaimer
                </h3>
                <ul className="list-disc pl-5 text-xs text-slate-600 dark:text-slate-400 space-y-1">
                  {report.methodologyNotes.map((n, i) => (
                    <li key={`n-${i}`}>{n}</li>
                  ))}
                </ul>
                <p className="p-3.5 bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg text-xs text-slate-600 dark:text-slate-400">
                  {report.disclaimer}
                </p>
              </div>
            </div>
          )}
        </section>
      )}
    </div>
  );
};
