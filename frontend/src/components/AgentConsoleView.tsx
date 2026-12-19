import React, { useEffect, useState } from "react";
import { IconAlertTriangle, IconCheck, IconCpu, IconDownload, IconRefresh, IconSearch, IconShield } from "./Icons";
import { InteractiveChart } from "./InteractiveChart";
import { marketApi, researchApi } from "../api";
import { safeFileStem, triggerBlobDownload } from "../utils/reportExport";
import type {
  MLTrajectory,
  ResearchChartResponse,
  ResearchTask,
  StockSearchResult,
  TechnicalChartPoint,
} from "../types";

interface AgentConsoleViewProps {
  currentStock: StockSearchResult | null;
  defaultPeriod?: string;
  tasks: ResearchTask[];
  onRefreshTasks: () => void;
  onSelectTask?: (task: ResearchTask) => void;
}

type DemoMode = "live" | "recoverable_price_glitch" | "missing_news_feed";

const QUICK_PROMPTS: Array<{ label: string; prompt: string }> = [
  {
    label: "Full Research: Reliance (1Y)",
    prompt: "Run comprehensive research and risk analysis for Reliance Industries over 1y",
  },
  {
    label: "Full Due Diligence: Apple",
    prompt: "Conduct full equity due diligence, valuation & risk audit for Apple over 1y",
  },
  {
    label: "Focused Tech + News: TCS",
    prompt: "Analyze technical momentum, earnings news & risks for TCS over 6m",
  },
  {
    label: "Volatility & Risk Audit: NVIDIA",
    prompt: "Run volatility, drawdown, and cross-agent conflict check for NVIDIA over 1y",
  },
];

export function AgentConsoleView({
  currentStock,
  defaultPeriod = "1 year",
  tasks,
  onRefreshTasks,
  onSelectTask,
}: AgentConsoleViewProps) {
  const [submitting, setSubmitting] = useState(false);
  const [promptText, setPromptText] = useState(
    currentStock
      ? `Run comprehensive research and risk analysis for ${currentStock.company_name} (${currentStock.ticker}) over ${defaultPeriod === "6 months" ? "6m" : "1y"}`
      : "Run comprehensive research and risk analysis for Reliance Industries over 1y"
  );
  const [tickerOverride, setTickerOverride] = useState("");
  const [maxRetries, setMaxRetries] = useState<number>(2);
  const [demoMode, setDemoMode] = useState<DemoMode>("live");
  const [saveHistory, setSaveHistory] = useState<boolean>(true);
  const [orchestrateError, setOrchestrateError] = useState<string | null>(null);

  const [selectedTaskId, setSelectedTaskId] = useState<number | null>(tasks[0]?.id ?? null);
  const [ephemeralTask, setEphemeralTask] = useState<ResearchTask | null>(null);
  const [taskDetail, setTaskDetail] = useState<ResearchTask | null>(null);
  const [chartData, setChartData] = useState<ResearchChartResponse | null>(null);
  const [chartPeriod, setChartPeriod] = useState<string | null>(null);
  const [overrideChartRows, setOverrideChartRows] = useState<TechnicalChartPoint[] | null>(null);
  const [overrideTrajectory, setOverrideTrajectory] = useState<MLTrajectory | null>(null);
  const [loadingChart, setLoadingChart] = useState(false);
  const [chartError, setChartError] = useState<string | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  // Sync prompt suggestion when user selects a different stock in Stock Research
  useEffect(() => {
    if (currentStock) {
      setPromptText(
        `Run comprehensive research and risk analysis for ${currentStock.company_name} (${currentStock.ticker}) over ${defaultPeriod}`
      );
      setTickerOverride(currentStock.ticker);
    }
  }, [currentStock?.ticker, currentStock?.company_name, defaultPeriod]);

  useEffect(() => {
    if (selectedTaskId == null && !ephemeralTask && tasks.length > 0) {
      setSelectedTaskId(tasks[0].id);
    }
  }, [tasks, selectedTaskId, ephemeralTask]);

  const activeSummary =
    selectedTaskId === 0
      ? ephemeralTask
      : tasks.find((t) => t.id === selectedTaskId) || taskDetail || null;

  useEffect(() => {
    if (selectedTaskId == null || selectedTaskId === 0) {
      if (selectedTaskId === 0 && ephemeralTask) {
        setTaskDetail(ephemeralTask);
      } else {
        setTaskDetail(null);
        setChartData(null);
      }
      return;
    }

    let active = true;
    setLoadingDetail(true);
    setOverrideChartRows(null);
    setOverrideTrajectory(null);
    setChartError(null);

    const fetchDetail = () =>
      researchApi
        .get(selectedTaskId)
        .then((detail) => {
          if (!active) return;
          setTaskDetail(detail);
          setChartPeriod(detail.analysis_period);
          if (detail.status === "completed") {
            return researchApi
              .chart(detail.id)
              .then((c) => {
                if (active) setChartData(c);
              })
              .catch(() => {
                if (active) setChartData(null);
              });
          }
          setChartData(null);
          return undefined;
        })
        .catch(() => {
          if (active) {
            setTaskDetail(null);
            setChartData(null);
          }
        })
        .finally(() => {
          if (active) setLoadingDetail(false);
        });

    fetchDetail();

    const isRunning = activeSummary?.status === "pending" || activeSummary?.status === "processing";
    const interval = isRunning ? setInterval(fetchDetail, 1500) : null;

    return () => {
      active = false;
      if (interval) clearInterval(interval);
    };
  }, [selectedTaskId, activeSummary?.status, ephemeralTask]);

  const handleChartPeriodChange = async (newPeriod: string) => {
    const task = taskDetail && taskDetail.id === selectedTaskId ? taskDetail : activeSummary;
    if (!task) return;
    setChartPeriod(newPeriod);
    setChartError(null);

    if (newPeriod === task.analysis_period && chartData) {
      setOverrideChartRows(null);
      setOverrideTrajectory(null);
      return;
    }

    setLoadingChart(true);
    try {
      const res = await marketApi.getTechnical(task.market, task.ticker, newPeriod);
      setOverrideChartRows(res.rows);
      setOverrideTrajectory(res.analysis?.ml_trajectory || null);
    } catch (err: any) {
      setChartError(err?.message || "Failed to load chart data for the selected period.");
    } finally {
      setLoadingChart(false);
    }
  };

  const handleRunOrchestration = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const cleaned = promptText.trim();
    if (!cleaned) return;
    setSubmitting(true);
    setOrchestrateError(null);
    try {
      const result = await researchApi.orchestrate({
        prompt: cleaned,
        ticker_override: tickerOverride.trim() || undefined,
        max_retries: maxRetries,
        demo_mode: demoMode,
        save_history: saveHistory,
      });
      if (saveHistory && result.id > 0) {
        setEphemeralTask(null);
        setSelectedTaskId(result.id);
        setTaskDetail(result);
        onRefreshTasks();
      } else {
        setEphemeralTask(result);
        setSelectedTaskId(0);
        setTaskDetail(result);
      }
    } catch (err: any) {
      setOrchestrateError(err?.message || "Failed to launch LangGraph Supervisor orchestration.");
    } finally {
      setSubmitting(false);
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case "completed":
        return <span className="task-status-pill completed">Completed</span>;
      case "processing":
      case "pending":
        return (
          <span className="task-status-pill processing">
            <span className="spinner-dot" /> Analyzing…
          </span>
        );
      case "failed":
        return <span className="task-status-pill failed">Failed</span>;
      default:
        return <span className="task-status-pill">{status}</span>;
    }
  };

  const displayedTask =
    selectedTaskId === 0
      ? ephemeralTask
      : taskDetail && taskDetail.id === selectedTaskId
      ? taskDetail
      : activeSummary;

  const totalCount = tasks.length;
  const completedCount = tasks.filter((t) => t.status === "completed").length;
  const processingCount = tasks.filter((t) => t.status === "processing" || t.status === "pending").length;
  const failedCount = tasks.filter((t) => t.status === "failed").length;

  return (
    <div className="agent-console-container">
      {/* KPI Summary Strip */}
      <div className="supervisor-kpi-strip">
        <div className="supervisor-kpi-card">
          <span className="kpi-label">Total Tasks</span>
          <strong className="kpi-value">{totalCount}</strong>
        </div>
        <div className="supervisor-kpi-card">
          <span className="kpi-label">Completed</span>
          <strong className="kpi-value val-pos">{completedCount}</strong>
        </div>
        <div className="supervisor-kpi-card">
          <span className="kpi-label">Processing</span>
          <strong className="kpi-value">{processingCount}</strong>
        </div>
        <div className="supervisor-kpi-card">
          <span className="kpi-label">Failed</span>
          <strong className="kpi-value val-neg">{failedCount}</strong>
        </div>
      </div>

      {/* LangGraph Supervisor Command Deck */}
      <section className="supervisor-command-deck" aria-label="Supervisor Agent and Multi-Agent Orchestration">
        <div className="supervisor-deck-header">
          <div className="supervisor-title-group">
            <IconCpu size={18} className="engine-icon" />
            <h2 className="agent-console-title">Supervisor Agent &amp; Multi-Agent Orchestration</h2>
          </div>
          <button
            type="button"
            className="btn-refresh-tasks"
            onClick={onRefreshTasks}
            title="Refresh research history"
          >
            <IconRefresh size={16} />
          </button>
        </div>

        <form className="supervisor-prompt-form" onSubmit={handleRunOrchestration}>
          <div className="supervisor-prompt-row">
            <div className="supervisor-prompt-input-wrap">
              <IconSearch size={16} className="prompt-search-icon" />
              <input
                type="text"
                className="supervisor-prompt-input"
                value={promptText}
                onChange={(e) => setPromptText(e.target.value)}
                placeholder="Run comprehensive research and risk analysis for Reliance Industries over 1y"
                aria-label="Natural-language research request"
                maxLength={500}
              />
            </div>
            <button type="submit" className="btn-trigger-research" disabled={submitting || !promptText.trim()}>
              <IconCpu size={16} />
              <span>{submitting ? "Orchestrating…" : "Run Orchestration"}</span>
            </button>
          </div>

          <div className="supervisor-controls-grid">
            <label className="supervisor-control-field">
              <span>Optional Ticker Override</span>
              <input
                type="text"
                value={tickerOverride}
                onChange={(e) => setTickerOverride(e.target.value)}
                placeholder="Auto-detect from prompt (or e.g. AAPL)"
                maxLength={20}
              />
            </label>

            <label className="supervisor-control-field">
              <span>Max Retries per Failed Step</span>
              <select
                value={maxRetries}
                onChange={(e) => setMaxRetries(Number(e.target.value))}
              >
                <option value={0}>0 Retries (Fail Fast)</option>
                <option value={1}>1 Retry</option>
                <option value={2}>2 Retries (Default)</option>
                <option value={3}>3 Retries</option>
              </select>
            </label>

            <label className="supervisor-control-field">
              <span>Failure Recovery Demo Mode</span>
              <select
                value={demoMode}
                onChange={(e) => setDemoMode(e.target.value as DemoMode)}
              >
                <option value="live">Live Mode (No Simulated Failures)</option>
                <option value="recoverable_price_glitch">Recoverable Price Glitch (Retries &amp; Recovers)</option>
                <option value="missing_news_feed">Missing News Feed (Partial Completion)</option>
              </select>
            </label>

            <label className="supervisor-checkbox-field">
              <input
                type="checkbox"
                checked={saveHistory}
                onChange={(e) => setSaveHistory(e.target.checked)}
              />
              <span>Save Report to Research History</span>
            </label>
          </div>
        </form>

        {orchestrateError && (
          <div className="report-failed-notice">{orchestrateError}</div>
        )}

        <div className="supervisor-pipeline-strip">
          <span className="strip-label">Agent Plan:</span>
          <span className="pipeline-pill active">Auto-Plan from Query</span>
          <span className="pipeline-pill">Market Data</span>
          <span className="pipeline-pill">Fundamental</span>
          <span className="pipeline-pill">Technical</span>
          <span className="pipeline-pill">News &amp; Sentiment</span>
          <span className="pipeline-pill">Risk Analysis</span>
        </div>

        <div className="supervisor-quick-presets">
          <span className="strip-label">Quick Research Requests:</span>
          {QUICK_PROMPTS.map((qp) => (
            <button
              key={qp.label}
              type="button"
              className="quick-preset-btn"
              onClick={() => {
                setPromptText(qp.prompt);
                setTickerOverride("");
              }}
            >
              {qp.label}
            </button>
          ))}
        </div>
      </section>

      {/* Research Tasks Workspace */}
      <div className="agent-tasks-split-view">
        {/* Task List Left Column */}
        <div className="task-history-list-panel">
          <div className="task-panel-header">
            <h4>Research History &amp; Pipeline</h4>
            <span className="task-count">{tasks.length} Reports</span>
          </div>

          {tasks.length === 0 ? (
            <div className="empty-task-history">
              <p>No research reports executed yet.</p>
              <span>Enter a prompt above or click any preset to launch the LangGraph Supervisor.</span>
            </div>
          ) : (
            <ul className="task-item-list">
              {tasks.map((task) => {
                const isSelected = selectedTaskId === task.id;
                return (
                  <li
                    key={task.id}
                    className={`task-row-item ${isSelected ? "selected" : ""}`}
                    onClick={() => {
                      setSelectedTaskId(task.id);
                      if (onSelectTask) onSelectTask(task);
                    }}
                  >
                    <div className="task-row-top">
                      <strong className="task-ticker">{task.ticker}</strong>
                      <span className={`task-market-badge market-${task.market.toLowerCase()}`}>
                        {task.market}
                      </span>
                      {getStatusBadge(task.status)}
                    </div>
                    <div className="task-row-name">{task.company_name}</div>
                    <div className="task-row-date">
                      {task.analysis_period} ·{" "}
                      {new Date(task.created_at).toLocaleDateString(undefined, {
                        month: "short",
                        day: "numeric",
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        {/* Task Detail View Right Column */}
        <div className="task-report-viewer-panel">
          {displayedTask ? (
            <div>
              <div className="viewer-header">
                <div>
                  <h3 className="viewer-title">
                    {displayedTask.company_name} ({displayedTask.ticker})
                  </h3>
                  <span className="viewer-subtitle">
                    Market: {displayedTask.market} · Window: {displayedTask.analysis_period} · Dispatched:{" "}
                    {new Date(displayedTask.created_at).toLocaleString()}
                  </span>
                </div>
                {getStatusBadge(displayedTask.status)}
              </div>

              {displayedTask.status === "failed" && (
                <div className="report-failed-notice">
                  <strong>Analysis Interrupted:</strong> {displayedTask.error || "Unknown error occurred."}
                </div>
              )}

              {(displayedTask.status === "processing" || displayedTask.status === "pending") && (
                <div className="report-processing-state">
                  <div className="processing-spinner" />
                  <h4>LangGraph Supervisor Orchestrating Agents</h4>
                  <p>
                    {displayedTask.orchestration?.current_step
                      ? `Current stage: ${displayedTask.orchestration.current_step.replace(/_/g, " ")} (${displayedTask.orchestration.progress_pct}% complete)`
                      : "Parsing research request, planning steps, and dispatching specialized agents…"}
                  </p>
                </div>
              )}

              {displayedTask.orchestration && (
                <section className="supervisor-orchestration-card" aria-label="LangGraph Supervisor Orchestration">
                  <div className="supervisor-card-top">
                    <div className="supervisor-title-group">
                      <IconCpu size={16} />
                      <h4 className="supervisor-card-title">
                        Supervisor Execution ({displayedTask.orchestration.graph_engine})
                      </h4>
                    </div>
                    <div className="supervisor-progress-pill">
                      <span>{displayedTask.orchestration.progress_pct}% Complete</span>
                    </div>
                  </div>

                  <div className="supervisor-progress-track" aria-hidden="true">
                    <div
                      className="supervisor-progress-fill"
                      style={{ width: `${displayedTask.orchestration.progress_pct}%` }}
                    />
                  </div>

                  {displayedTask.orchestration.understood_request && (
                    <div className="supervisor-request-box">
                      <div className="supervisor-request-meta">
                        <span className="condition-indicator-tag">
                          Intent: {displayedTask.orchestration.understood_request.intent.replace(/_/g, " ")}
                        </span>
                        <span className="supervisor-focus-label">
                          Focus: {displayedTask.orchestration.understood_request.focus_agents.join(" → ")}
                        </span>
                        {displayedTask.orchestration.max_retries != null && (
                          <span className="supervisor-focus-label">
                            Retry Limit: {displayedTask.orchestration.max_retries}
                          </span>
                        )}
                      </div>
                      <p className="supervisor-user-query">
                        {displayedTask.orchestration.understood_request.user_query}
                      </p>
                    </div>
                  )}

                  {displayedTask.orchestration.plan.length > 0 && (
                    <div className="supervisor-plan-grid">
                      {displayedTask.orchestration.plan.map((step) => (
                        <div key={step.step_id} className={`supervisor-step-item status-${step.status}`}>
                          <div className="supervisor-step-head">
                            <span className="supervisor-step-title">{step.title}</span>
                            <span className={`supervisor-step-badge status-${step.status}`}>
                              {step.status.replace(/_/g, " ")}
                            </span>
                          </div>
                          <div className="supervisor-step-agent">
                            Assigned: {step.assigned_agent}
                            {step.attempts && step.attempts > 1 ? ` · Attempts: ${step.attempts}/${step.max_attempts}` : ""}
                          </div>
                          {step.output_summary && (
                            <div className="supervisor-step-summary">{step.output_summary}</div>
                          )}
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Retry Events Log */}
                  {(displayedTask.orchestration.retry_log?.length ?? 0) > 0 && (
                    <div className="supervisor-subbox">
                      <h5 className="supervisor-subbox-title">Retry &amp; Recovery Events</h5>
                      <ul className="supervisor-validation-checks">
                        {displayedTask.orchestration.retry_log!.map((r, idx) => (
                          <li key={idx} className={r.outcome === "recovered" ? "passed" : "failed"}>
                            {r.outcome === "recovered" ? <IconCheck size={13} /> : <IconAlertTriangle size={13} />}
                            <span>
                              <strong>[{r.agent}] Attempt {r.attempt}/{r.max_retries + 1} ({r.outcome.toUpperCase()}):</strong>{" "}
                              {r.reason}
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {/* Incomplete / Failed Retrieval Handling */}
                  {(displayedTask.orchestration.incomplete_outputs?.length ?? 0) > 0 && (
                    <div className="supervisor-subbox warn">
                      <h5 className="supervisor-subbox-title">Handled Retrieval Failures &amp; Incomplete Outputs</h5>
                      <ul className="supervisor-validation-checks">
                        {displayedTask.orchestration.incomplete_outputs!.map((inc, idx) => (
                          <li key={idx} className="failed">
                            <IconAlertTriangle size={13} />
                            <span>
                              <strong>[{inc.agent}] {inc.reason}</strong> — {inc.handled_by}
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {/* Identified Conflicting Findings */}
                  {(displayedTask.orchestration.conflicts?.length ?? 0) > 0 && (
                    <div className="supervisor-subbox warn">
                      <h5 className="supervisor-subbox-title">Conflicting Findings Identified</h5>
                      <ul className="supervisor-validation-checks">
                        {displayedTask.orchestration.conflicts!.map((c, idx) => (
                          <li key={idx} className="failed">
                            <IconAlertTriangle size={13} />
                            <span>
                              <strong>[{c.agents.join(" vs ")}] {c.title}:</strong> {c.detail}
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {Object.keys(displayedTask.orchestration.agent_outputs || {}).length > 0 && (
                    <div className="supervisor-outputs-row">
                      {Object.values(displayedTask.orchestration.agent_outputs).map((ao) => (
                        <div key={ao.agent} className="supervisor-output-chip">
                          <div className="supervisor-output-head">
                            <strong>{ao.agent}</strong>
                            <span className={`supervisor-valid-tag ${ao.validated ? "ok" : "warn"}`}>
                              {ao.validated ? "Validated ✓" : "Check Flags"}
                            </span>
                          </div>
                          <span className="supervisor-output-label">
                            {ao.label}
                            {ao.score != null ? ` (${ao.score >= 0 ? "+" : ""}${ao.score.toFixed(2)})` : ""}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}

                  {displayedTask.orchestration.validation && (
                    <div
                      className={`supervisor-validation-box status-${displayedTask.orchestration.validation.overall_status}`}
                    >
                      <div className="supervisor-validation-head">
                        <div className="supervisor-title-group">
                          <IconShield size={15} />
                          <strong>
                            Validation &amp; Final Trigger:{" "}
                            {displayedTask.orchestration.validation.overall_status.replace(/_/g, " ").toUpperCase()}
                          </strong>
                        </div>
                        <span>
                          {displayedTask.orchestration.validation.verdict} (Confidence:{" "}
                          {displayedTask.orchestration.validation.confidence})
                        </span>
                      </div>
                      {displayedTask.orchestration.validation.trigger_reason && (
                        <div className="supervisor-trigger-note">
                          {displayedTask.orchestration.validation.trigger_reason}
                        </div>
                      )}
                      <ul className="supervisor-validation-checks">
                        {displayedTask.orchestration.validation.checks.map((chk) => (
                          <li key={chk.id} className={chk.passed ? "passed" : "failed"}>
                            {chk.passed ? <IconCheck size={13} /> : <IconAlertTriangle size={13} />}
                            <span>
                              <strong>{chk.label}:</strong> {chk.detail}
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </section>
              )}

              {displayedTask.status === "completed" && (
                <div className="report-completed-content">
                  {loadingDetail && !displayedTask.report ? (
                    <p className="loading-text">Loading full multi-agent report and charts…</p>
                  ) : (
                    <>
                      {(overrideChartRows || (chartData && chartData.rows.length > 1)) && (
                        <InteractiveChart
                          rows={overrideChartRows || chartData?.rows || []}
                          technicalRows={overrideChartRows || chartData?.rows}
                          mlTrajectory={overrideTrajectory ?? chartData?.ml_trajectory ?? null}
                          market={displayedTask.market}
                          period={chartPeriod || displayedTask.analysis_period}
                          onPeriodChange={handleChartPeriodChange}
                          loading={loadingChart}
                          error={chartError}
                        />
                      )}

                      {displayedTask.report ? (
                        <div className="research-report-text-box">
                          <div className="report-box-header">
                            <span>Full Multi-Agent Research Report</span>
                            <div className="report-download-actions">
                              {displayedTask.id > 0 && (
                                <a
                                  className="btn-download-report"
                                  href={researchApi.downloadUrl(displayedTask.id, "txt")}
                                  download={`${safeFileStem(displayedTask.ticker)}_research_report_${displayedTask.id}.txt`}
                                >
                                  <IconDownload size={14} />
                                  <span>Download .TXT</span>
                                </a>
                              )}
                              <button
                                type="button"
                                className="btn-download-report"
                                onClick={() => {
                                  const md =
                                    `# ${displayedTask.company_name} (${displayedTask.ticker}) — Multi-Agent Research Report\n\n` +
                                    `- **Market:** ${displayedTask.market}\n` +
                                    `- **Analysis Period:** ${displayedTask.analysis_period}\n\n` +
                                    `\`\`\`text\n${displayedTask.report}\n\`\`\`\n`;
                                  triggerBlobDownload(
                                    `${safeFileStem(displayedTask.ticker)}_research_report_${displayedTask.id || "live"}.md`,
                                    md,
                                    "text/markdown;charset=utf-8"
                                  );
                                }}
                              >
                                <IconDownload size={14} />
                                <span>Download .MD</span>
                              </button>
                            </div>
                          </div>
                          <pre className="research-report-pre">{displayedTask.report}</pre>
                          <div className="technical-disclaimer-bar">
                            <span>
                              Note: Reports rely on external market, financial, and news feeds that may
                              be delayed or incomplete and cannot be guaranteed 100% accurate.
                            </span>
                          </div>
                        </div>
                      ) : (
                        <p className="no-agents-fallback">
                          Report completed, but full text was not returned.
                        </p>
                      )}
                    </>
                  )}
                </div>
              )}
            </div>
          ) : (
            <div className="viewer-empty-state">
              <IconCpu size={36} className="empty-cpu-icon" />
              <h3>Launch Autonomous LangGraph Multi-Agent Orchestration</h3>
              <p>
                Enter a natural-language research request or click a preset above. The Supervisor Agent will
                parse the target, plan steps, dispatch specialists, retry failures, flag conflicts, and generate
                the validated report.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
