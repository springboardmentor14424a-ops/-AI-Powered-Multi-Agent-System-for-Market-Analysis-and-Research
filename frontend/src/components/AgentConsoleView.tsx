import React, { useEffect, useState } from "react";
import { IconCpu, IconDownload, IconRefresh } from "./Icons";
import { InteractiveChart } from "./InteractiveChart";
import { marketApi, researchApi } from "../api";
import { safeFileStem, triggerBlobDownload } from "../utils/reportExport";
import type {
  Market,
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

const PERIOD_OPTIONS = ["1 month", "3 months", "6 months", "1 year", "5 years"];

export function AgentConsoleView({
  currentStock,
  defaultPeriod = "6 months",
  tasks,
  onRefreshTasks,
  onSelectTask,
}: AgentConsoleViewProps) {
  const [submitting, setSubmitting] = useState(false);
  const [selectedPeriod, setSelectedPeriod] = useState(defaultPeriod);
  const [selectedTaskId, setSelectedTaskId] = useState<number | null>(tasks[0]?.id ?? null);
  const [taskDetail, setTaskDetail] = useState<ResearchTask | null>(null);
  const [chartData, setChartData] = useState<ResearchChartResponse | null>(null);
  const [chartPeriod, setChartPeriod] = useState<string | null>(null);
  const [overrideChartRows, setOverrideChartRows] = useState<TechnicalChartPoint[] | null>(null);
  const [overrideTrajectory, setOverrideTrajectory] = useState<MLTrajectory | null>(null);
  const [loadingChart, setLoadingChart] = useState(false);
  const [chartError, setChartError] = useState<string | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  useEffect(() => {
    setSelectedPeriod(defaultPeriod);
  }, [defaultPeriod]);

  // Keep a valid selection when task list updates
  useEffect(() => {
    if (selectedTaskId == null && tasks.length > 0) {
      setSelectedTaskId(tasks[0].id);
    }
  }, [tasks, selectedTaskId]);

  const activeSummary = tasks.find((t) => t.id === selectedTaskId) || taskDetail || null;

  // Fetch full report + chart whenever the selected task changes or transitions to completed/failed
  useEffect(() => {
    if (selectedTaskId == null) {
      setTaskDetail(null);
      setChartData(null);
      return;
    }

    let active = true;
    setLoadingDetail(true);
    setOverrideChartRows(null);
    setOverrideTrajectory(null);
    setChartError(null);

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

    return () => {
      active = false;
    };
  }, [selectedTaskId, activeSummary?.status]);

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

  const handleStartTask = async (ticker: string, market: Market, companyName: string) => {
    if (!ticker) return;
    setSubmitting(true);
    try {
      const newTask = await researchApi.create({
        ticker,
        market,
        company_name: companyName || ticker,
        analysis_period: selectedPeriod,
      });
      setSelectedTaskId(newTask.id);
      setTaskDetail(newTask);
      onRefreshTasks();
    } catch (err: any) {
      alert(err.message || "Failed to trigger AI research task.");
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

  const displayedTask = taskDetail && taskDetail.id === selectedTaskId ? taskDetail : activeSummary;

  return (
    <div className="agent-console-container">
      {/* Top Banner */}
      <div className="agent-console-header">
        <div>
          <h2 className="agent-console-title">Multi-Agent Intelligence Console</h2>
          <p className="agent-console-desc">
            User-specific research pipeline combining Technical, Fundamental, Sentiment, and Risk agents.
          </p>
        </div>

        <div className="agent-console-actions">
          <select
            className="agent-period-select"
            value={selectedPeriod}
            onChange={(e) => setSelectedPeriod(e.target.value)}
            aria-label="Analysis period for research run"
          >
            {PERIOD_OPTIONS.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>

          {currentStock && (
            <button
              type="button"
              className="btn-trigger-research"
              disabled={submitting}
              onClick={() => handleStartTask(currentStock.ticker, currentStock.market, currentStock.company_name)}
            >
              <IconCpu size={18} />
              <span>
                {submitting ? "Deploying Agents…" : `Run AI Research on ${currentStock.ticker}`}
              </span>
            </button>
          )}

          <button
            type="button"
            className="btn-refresh-tasks"
            onClick={onRefreshTasks}
            title="Refresh tasks"
          >
            <IconRefresh size={16} />
          </button>
        </div>
      </div>

      {/* Grid of 4 Specialized Agents Overview */}
      <div className="agent-roster-grid">
        <div className="agent-roster-card">
          <div className="roster-card-header">
            <div className="roster-avatar fundamental">📊</div>
            <div>
              <h4 className="roster-name">Fundamental Agent</h4>
              <span className="roster-role">Ratios, Trends &amp; Peers</span>
            </div>
            <span className="roster-status-pill active">Online</span>
          </div>
          <p className="roster-desc">
            Analyzes revenue growth, margins, ROE, debt leverage, P/E &amp; P/B ratios, multi-year trends, peer medians, and data quality.
          </p>
        </div>

        <div className="agent-roster-card">
          <div className="roster-card-header">
            <div className="roster-avatar technical">📈</div>
            <div>
              <h4 className="roster-name">Technical Agent</h4>
              <span className="roster-role">SMA, EMA, RSI, MACD &amp; Volatility</span>
            </div>
            <span className="roster-status-pill active">Online</span>
          </div>
          <p className="roster-desc">
            Evaluates historical price trends, SMA/EMA crossovers, RSI(14), MACD, historical volatility, and predefined technical conditions.
          </p>
        </div>

        <div className="agent-roster-card">
          <div className="roster-card-header">
            <div className="roster-avatar risk">🛡️</div>
            <div>
              <h4 className="roster-name">Risk Agent</h4>
              <span className="roster-role">Volatility, VaR &amp; Beta</span>
            </div>
            <span className="roster-status-pill active">Online</span>
          </div>
          <p className="roster-desc">
            Calculates annualised volatility, maximum drawdown, 1-day 95% VaR, market beta, and VIX / India VIX context.
          </p>
        </div>

        <div className="agent-roster-card">
          <div className="roster-card-header">
            <div className="roster-avatar sentiment">💬</div>
            <div>
              <h4 className="roster-name">Sentiment Agent</h4>
              <span className="roster-role">Headlines &amp; News Tone</span>
            </div>
            <span className="roster-status-pill active">Online</span>
          </div>
          <p className="roster-desc">
            Scores financial news headlines over the analysis window using the trained sentiment classifier or keyword fallback.
          </p>
        </div>
      </div>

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
              <span>Click &quot;Run AI Research&quot; on any stock to dispatch all 4 agents.</span>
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
                  <h4>Agents Are Synthesizing Intelligence</h4>
                  <p>Processing historical prices, technical indicators, fundamentals, sentiment, and risk…</p>
                </div>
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
                              <a
                                className="btn-download-report"
                                href={researchApi.downloadUrl(displayedTask.id, "txt")}
                                download={`${safeFileStem(displayedTask.ticker)}_research_report_${displayedTask.id}.txt`}
                              >
                                <IconDownload size={14} />
                                <span>Download .TXT</span>
                              </a>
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
                                    `${safeFileStem(displayedTask.ticker)}_research_report_${displayedTask.id}.md`,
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
              <h3>Select a Research Task</h3>
              <p>Choose any previous report from the list or trigger a new multi-agent analysis.</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
