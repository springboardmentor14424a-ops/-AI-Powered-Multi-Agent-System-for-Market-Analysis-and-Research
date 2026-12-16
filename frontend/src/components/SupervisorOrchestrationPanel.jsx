import React, { useState } from 'react';
import {
  GitBranch,
  Play,
  CheckCircle2,
  XCircle,
  AlertTriangle,
  RefreshCw,
  ShieldCheck,
  Clock,
  Info,
  Sparkles,
  Bot
} from 'lucide-react';
import { marketApi } from '../services/api';

const SIMULATION_MODES = [
  { id: 'none', label: 'Normal Live Run (No Simulated Failure)', agent: null, failAttempts: 0 },
  { id: 'news_recover', label: 'News Agent Fails 1x → Retries & Recovers', agent: 'sentiment', failAttempts: 1 },
  { id: 'news_exhaust', label: 'News Agent Fails All Retries → Marked Unavailable', agent: 'sentiment', failAttempts: 5 },
  { id: 'tech_recover', label: 'Technical Agent Fails 1x → Retries & Recovers', agent: 'technical', failAttempts: 1 },
];

export default function SupervisorOrchestrationPanel({
  ticker,
  market,
  period,
  initialData,
  isLoading: parentLoading,
}) {
  const [data, setData] = useState(null);
  const [researchGoal, setResearchGoal] = useState('');
  const [maxRetries, setMaxRetries] = useState(2);
  const [simMode, setSimMode] = useState('none');
  const [isRunning, setIsRunning] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  // Prefer user-triggered simulation run if executed for current ticker/market/period, else parentData
  const activeReport =
    data && data.ticker === ticker && data.market === market && data.period === period
      ? data
      : initialData;

  const handleRunSupervisor = async (e) => {
    e.preventDefault();
    setIsRunning(true);
    setErrorMsg('');
    const sim = SIMULATION_MODES.find((m) => m.id === simMode) || SIMULATION_MODES[0];

    try {
      const res = await marketApi.runSupervisorOrchestration({
        ticker,
        market,
        period,
        research_goal: researchGoal.trim() || undefined,
        max_retries: Number(maxRetries),
        simulate_failure_agent: sim.agent,
        simulate_failure_attempts: sim.failAttempts,
      });
      setData(res);
    } catch (err) {
      setErrorMsg(err.message || 'Supervisor orchestration failed.');
    } finally {
      setIsRunning(false);
    }
  };

  if (parentLoading && !activeReport) {
    return (
      <div className="glass-panel rounded-3xl p-8 bg-white border border-[#8DB9F0]/30 text-center text-xs text-slate-500 font-mono">
        Running LangGraph Supervisor orchestration across all specialized agents...
      </div>
    );
  }

  const orch = activeReport?.orchestration || {};
  const planSteps = orch.plan_steps || [];
  const statuses = orch.agent_statuses || {};
  const attempts = orch.attempts || {};
  const validations = orch.validation_results || {};
  const conflicts = activeReport?.conflicting_findings || orch.conflicting_findings || [];
  const limitations = activeReport?.limitations || orch.limitations || [];
  const execLog = orch.execution_log || [];

  const statusBadge = (st) => {
    if (st === 'Completed') return 'bg-emerald-100 text-emerald-800 border-emerald-200';
    if (st === 'Unavailable') return 'bg-rose-100 text-rose-800 border-rose-200';
    return 'bg-amber-100 text-amber-800 border-amber-200';
  };

  return (
    <div className="space-y-6">
      {/* Interactive LangGraph Supervisor Control Bar */}
      <form
        onSubmit={handleRunSupervisor}
        className="glass-panel rounded-3xl p-5 sm:p-6 bg-white border border-[#d7d4f2] shadow-sm space-y-4"
      >
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center space-x-2">
            <span className="p-2 rounded-xl bg-[#E9E8F8] text-[#524398] border border-[#d7d4f2]">
              <GitBranch className="w-4 h-4" />
            </span>
            <div>
              <h3 className="text-sm font-extrabold text-slate-900">
                LangGraph Supervisor Control & Resilience Testing
              </h3>
              <p className="text-[11px] text-slate-500">
                Plan steps, configure retry limits, or simulate an agent retrieval failure to verify fallback without fabrication.
              </p>
            </div>
          </div>

          <button
            type="submit"
            disabled={isRunning}
            className="px-4 py-2.5 rounded-2xl bg-gradient-to-r from-[#8DB9F0] to-[#6ea6ec] hover:from-[#79acec] hover:to-[#5694e4] disabled:opacity-50 text-slate-900 font-extrabold text-xs shadow-md flex items-center space-x-1.5 shrink-0"
          >
            {isRunning ? (
              <>
                <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                <span>Executing Graph...</span>
              </>
            ) : (
              <>
                <Play className="w-3.5 h-3.5" />
                <span>Run LangGraph Supervisor</span>
              </>
            )}
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 text-xs">
          <div className="md:col-span-2">
            <label className="block font-bold text-slate-700 mb-1">Research Request / Focus Goal (Optional)</label>
            <input
              type="text"
              value={researchGoal}
              onChange={(e) => setResearchGoal(e.target.value)}
              placeholder={`e.g. Evaluate ${ticker} valuation, momentum, news sentiment, and risks`}
              className="w-full px-3.5 py-2 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#8DB9F0]"
            />
          </div>

          <div>
            <label className="block font-bold text-slate-700 mb-1">Max Retries Limit</label>
            <select
              value={maxRetries}
              onChange={(e) => setMaxRetries(Number(e.target.value))}
              className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 font-mono font-bold focus:outline-none focus:ring-2 focus:ring-[#8DB9F0]"
            >
              {[0, 1, 2, 3].map((n) => (
                <option key={n} value={n}>{n} Retries (up to {n + 1} attempts)</option>
              ))}
            </select>
          </div>

          <div>
            <label className="block font-bold text-slate-700 mb-1">Failure / Retry Simulation</label>
            <select
              value={simMode}
              onChange={(e) => setSimMode(e.target.value)}
              className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 font-semibold focus:outline-none focus:ring-2 focus:ring-[#8DB9F0]"
            >
              {SIMULATION_MODES.map((m) => (
                <option key={m.id} value={m.id}>{m.label}</option>
              ))}
            </select>
          </div>
        </div>

        {errorMsg && (
          <div className="p-3 rounded-2xl bg-rose-50 border border-rose-200 text-xs text-rose-700 font-semibold">
            {errorMsg}
          </div>
        )}
      </form>

      {activeReport && (
        <>
          {/* Final Synthesized Verdict & Orchestration Stats Banner */}
          <div className="glass-panel rounded-3xl p-6 bg-gradient-to-r from-[#f4f3fb] via-white to-[#f0f6fd] border border-[#d7d4f2] shadow-md space-y-4">
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-slate-200/70">
              <div>
                <div className="flex flex-wrap items-center gap-2 text-xs font-mono font-bold text-[#524398] mb-1.5">
                  <Bot className="w-4 h-4" />
                  <span>Module 7: {orch.engine || 'LangGraph StateGraph Supervisor'}</span>
                  <span className="px-2.5 py-0.5 rounded-full bg-white border border-[#d7d4f2] text-slate-800">
                    Progress: {orch.progress_pct ?? 100}%
                  </span>
                </div>
                <h3 className="text-lg font-extrabold text-slate-900">
                  {activeReport.company_name || activeReport.ticker} ({activeReport.ticker} · {activeReport.market}) — Supervisor Synthesis
                </h3>
                <p className="text-[11px] font-mono text-slate-500 mt-1">
                  Goal: {orch.research_goal}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2.5">
                <div className="bg-white border border-[#E9E8F8] rounded-2xl px-4 py-2 text-right shadow-xs">
                  <span className="text-[10px] font-mono text-slate-500 uppercase">Final Verdict</span>
                  <p className="text-sm font-extrabold text-[#3575cb]">
                    {activeReport.recommendation} ({activeReport.confidence_score})
                  </p>
                </div>
                <div className="bg-white border border-[#E9E8F8] rounded-2xl px-4 py-2 text-right shadow-xs">
                  <span className="text-[10px] font-mono text-slate-500 uppercase">Target</span>
                  <p className="text-sm font-extrabold font-mono text-[#be6543]">
                    {activeReport.target_price}
                  </p>
                </div>
              </div>
            </div>

            <p className="text-xs sm:text-sm text-slate-700 leading-relaxed">
              {activeReport.executive_summary}
            </p>

            {/* Quick Orchestration Counters */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-1 text-xs font-mono">
              <div className="p-3 rounded-2xl bg-white/90 border border-slate-200">
                <span className="text-[10px] text-slate-400 uppercase block">Completed Agents</span>
                <strong className="text-base text-emerald-700">
                  {orch.completed_agents_count ?? 0} / {orch.total_planned_agents ?? 4}
                </strong>
              </div>
              <div className="p-3 rounded-2xl bg-white/90 border border-slate-200">
                <span className="text-[10px] text-slate-400 uppercase block">Unavailable Agents</span>
                <strong className={`text-base ${(orch.unavailable_agents_count || 0) > 0 ? 'text-rose-700' : 'text-slate-800'}`}>
                  {orch.unavailable_agents_count ?? 0}
                </strong>
              </div>
              <div className="p-3 rounded-2xl bg-white/90 border border-slate-200">
                <span className="text-[10px] text-slate-400 uppercase block">Retries Executed</span>
                <strong className="text-base text-amber-700">{orch.total_retries_performed ?? 0}</strong>
              </div>
              <div className="p-3 rounded-2xl bg-white/90 border border-slate-200">
                <span className="text-[10px] text-slate-400 uppercase block">Conflicts Flagged</span>
                <strong className={`text-base ${conflicts.length > 0 ? 'text-amber-700' : 'text-emerald-700'}`}>
                  {conflicts.length}
                </strong>
              </div>
            </div>
          </div>

          {/* Planned Steps, Validation Status & Retries Grid */}
          <div className="glass-panel rounded-3xl p-6 bg-white border border-slate-200 shadow-sm space-y-4">
            <div className="flex items-center space-x-2">
              <ShieldCheck className="w-4 h-4 text-[#3575cb]" />
              <h4 className="text-sm font-extrabold text-slate-900">
                Planned Research Steps, Task Tracking & Structured Output Validation
              </h4>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
              {planSteps.map((step) => {
                const key = step.agent_key;
                const st = statuses[key] || 'Pending';
                const att = attempts[key] || 0;
                const val = validations[key] || {};
                const agentOut =
                  activeReport.agents?.[
                    key === 'fundamental'
                      ? 'FundamentalAgent'
                      : key === 'technical'
                      ? 'TechnicalAgent'
                      : key === 'sentiment'
                      ? 'SentimentAgent'
                      : 'RiskAgent'
                  ] || {};

                return (
                  <div key={key} className="p-4 rounded-2xl bg-slate-50/80 border border-slate-200 space-y-2 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center space-x-2">
                        <span className="w-5 h-5 rounded-full bg-[#E9E8F8] text-[#524398] font-mono font-bold text-[11px] flex items-center justify-center">
                          {step.step_number}
                        </span>
                        <span className="font-extrabold text-slate-900">{step.agent_name}</span>
                      </div>
                      <span className={`inline-flex items-center space-x-1 px-2.5 py-0.5 rounded-full text-[10px] font-mono font-bold border ${statusBadge(st)}`}>
                        {st === 'Completed' ? <CheckCircle2 className="w-3 h-3" /> : <XCircle className="w-3 h-3" />}
                        <span>{st}</span>
                      </span>
                    </div>

                    <p className="text-[11px] text-slate-600">{step.objective}</p>

                    <div className="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-slate-200/70 text-[10px] font-mono text-slate-500">
                      <span>Attempts: <strong className="text-slate-800">{att} / {step.max_attempts}</strong></span>
                      <span>
                        Schema Validation:{' '}
                        <strong className={val.is_valid ? 'text-emerald-700' : 'text-rose-700'}>
                          {val.is_valid ? 'PASS' : 'FAILED'}
                        </strong>
                      </span>
                    </div>

                    {val.note && (
                      <p className="text-[11px] text-slate-500 italic">{val.note}</p>
                    )}

                    {agentOut.summary && (
                      <p className="text-[11px] text-slate-700 bg-white p-2.5 rounded-xl border border-slate-200/70 leading-relaxed">
                        {agentOut.summary}
                      </p>
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          {/* Conflicts & Limitations (if any) */}
          {(conflicts.length > 0 || limitations.length > 0) && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="glass-panel rounded-3xl p-5 bg-amber-50/70 border border-amber-200 space-y-2.5">
                <div className="flex items-center space-x-2 text-xs font-extrabold uppercase text-amber-900">
                  <AlertTriangle className="w-4 h-4 text-amber-600" />
                  <span>Identified Cross-Agent Conflicts ({conflicts.length})</span>
                </div>
                {conflicts.length === 0 ? (
                  <p className="text-xs text-slate-600">No inter-agent conflicts detected.</p>
                ) : (
                  <div className="space-y-2">
                    {conflicts.map((c, idx) => (
                      <div key={idx} className="p-3 rounded-2xl bg-white/95 border border-amber-200 text-xs">
                        <p className="font-bold text-slate-900">{c.title}</p>
                        <p className="text-[11px] text-slate-600 mt-0.5">{c.description}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="glass-panel rounded-3xl p-5 bg-slate-50 border border-slate-200 space-y-2.5">
                <div className="flex items-center space-x-2 text-xs font-extrabold uppercase text-slate-800">
                  <Info className="w-4 h-4 text-slate-600" />
                  <span>Reliability & Missing-Data Limitations ({limitations.length})</span>
                </div>
                <ul className="space-y-1.5 text-xs text-slate-600 list-disc pl-5">
                  {limitations.map((lim, i) => (
                    <li key={i} className="leading-relaxed">{lim}</li>
                  ))}
                </ul>
              </div>
            </div>
          )}

          {/* LangGraph Execution Trace Log */}
          <div className="glass-panel rounded-3xl p-6 bg-white border border-slate-200 shadow-sm space-y-3">
            <div className="flex items-center space-x-2">
              <Clock className="w-4 h-4 text-[#524398]" />
              <h4 className="text-sm font-extrabold text-slate-900">
                LangGraph Execution Trace ({execLog.length} transitions)
              </h4>
            </div>
            <div className="space-y-1.5 max-h-72 overflow-y-auto font-mono text-[11px]">
              {execLog.map((entry) => (
                <div
                  key={entry.step}
                  className="p-2.5 rounded-xl bg-slate-50 border border-slate-100 flex flex-col sm:flex-row sm:items-center justify-between gap-2"
                >
                  <div className="flex items-start sm:items-center space-x-2">
                    <span className="px-2 py-0.5 rounded bg-[#E9E8F8] text-[#524398] font-bold">
                      #{entry.step}
                    </span>
                    <span className="font-bold text-slate-800">{entry.node}</span>
                    <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                      entry.status === 'Error' || entry.status === 'MarkedUnavailable'
                        ? 'bg-rose-100 text-rose-800'
                        : entry.status === 'RetryScheduled'
                        ? 'bg-amber-100 text-amber-800'
                        : 'bg-emerald-100 text-emerald-800'
                    }`}>
                      {entry.status}
                    </span>
                    <span className="text-slate-600 font-sans">{entry.message}</span>
                  </div>
                  <span className="text-[10px] text-slate-400 shrink-0">{entry.timestamp}</span>
                </div>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
