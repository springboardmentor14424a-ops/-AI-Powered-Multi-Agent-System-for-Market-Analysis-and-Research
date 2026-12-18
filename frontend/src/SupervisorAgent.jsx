
import React, { useState } from "react";
import "./SupervisorAgent.css";

const API_URL = "http://127.0.0.1:8000";

const workflowSteps = [
  { title: "1. Fetch", subtitle: "Market Data", icon: "▤", color: "blue" },
  { title: "2. Fundamental", subtitle: "Analysis", icon: "▥", color: "green" },
  { title: "3. Technical", subtitle: "Analysis", icon: "⌁", color: "purple" },
  { title: "4. News &", subtitle: "Sentiment", icon: "▦", color: "yellow" },
  { title: "5. Risk", subtitle: "Analysis", icon: "♢", color: "pink" },
  { title: "6. Generate", subtitle: "Final Report", icon: "▤", color: "blue" },
];

const agentInfo = [
  {
    key: "fundamental",
    title: "Fundamental Analysis",
    icon: "▥",
    color: "green",
  },
  {
    key: "technical",
    title: "Technical Analysis",
    icon: "⌁",
    color: "purple",
  },
  {
    key: "news",
    title: "News & Sentiment",
    icon: "▦",
    color: "yellow",
  },
  {
    key: "risk",
    title: "Risk Analysis",
    icon: "♢",
    color: "pink",
  },
];

function findOutput(outputs, keyword) {
  const entry = Object.entries(outputs || {}).find(([key]) =>
    key.toLowerCase().includes(keyword)
  );
  return entry ? entry[1] : null;
}

function getText(value) {
  if (value == null) return "Analysis result is not available.";

  if (typeof value === "string") return value;

  if (typeof value === "object") {
    return (
      value.summary ||
      value.conclusion ||
      value.analysis ||
      value.message ||
      JSON.stringify(value, null, 2)
    );
  }

  return String(value);
}

function getStatus(item) {
  const status = String(item?.status || "pending").toLowerCase();

  if (["completed", "success", "done"].includes(status)) {
    return "completed";
  }

  if (["failed", "error", "unavailable"].includes(status)) {
    return "failed";
  }

  if (["running", "in_progress", "processing"].includes(status)) {
    return "running";
  }

  return "pending";
}

export default function SupervisorAgent({ token }) {
  const [ticker, setTicker] = useState("AMZN");
  const [companyName, setCompanyName] = useState("");
  const [market, setMarket] = useState("NASDAQ");
  const [period, setPeriod] = useState("1 Year");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const [activeTab, setActiveTab] = useState("findings");

  const report = result?.report;
  const outputs = report?.agent_outputs || {};
  const progress = report?.progress || [];
  const validation = report?.validation || {};
  const errors = report?.agent_errors || {};

  async function startResearch(event) {
    event.preventDefault();

    if (!ticker.trim()) {
      setError("Please enter a stock ticker.");
      return;
    }

    setLoading(true);
    setError("");
    setResult(null);
    setActiveTab("findings");

    try {
      const response = await fetch(`${API_URL}/supervisor/research`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          ticker: ticker.trim().toUpperCase(),
          company_name:
            companyName.trim() || ticker.trim().toUpperCase(),
          market,
          analysis_period: period,
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || "Supervisor research failed."
        );
      }

      setResult(data);
    } catch (err) {
      setError(err.message || "Unable to run supervisor.");
    } finally {
      setLoading(false);
    }
  }

  async function downloadReport() {
    if (!result?.report_id || !result?.download_url) return;

    try {
      setError("");

      const response = await fetch(
        `${API_URL}${result.download_url}`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(
          body.detail || "Unable to download report."
        );
      }

      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");

      anchor.href = url;
      anchor.download =
        result.filename || `${ticker}_research_report.pdf`;

      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();

      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.message || "Report download failed.");
    }
  }

  const getValidation = (name) => {
    const key = Object.keys(validation).find((item) =>
      item.toLowerCase().includes(name)
    );
    return key ? validation[key] : null;
  };

  
  const riskOutput = findOutput(outputs, "risk");

  // Your backend returns metrics inside nested objects.
  const historicalMetrics =
    riskOutput?.historical_risk_metrics || {};

  const betaMetrics = riskOutput?.beta || {};

  const reliabilityMetrics =
    riskOutput?.data_reliability || {};

  const summaryMetrics = [
    {
      label: "Overall Risk Level",
      value:
        riskOutput?.overall_risk_assessment || "Not available",
      type: "risk",
    },
    {
      label: "Annualized Volatility",
      value:
        historicalMetrics.annualized_volatility != null
          ? `${Number(
              historicalMetrics.annualized_volatility
            ).toFixed(2)}%`
          : "Not available",
    },
    {
      label: "Maximum Drawdown",
      value:
        historicalMetrics.maximum_drawdown != null
          ? `${Number(
              historicalMetrics.maximum_drawdown
            ).toFixed(2)}%`
          : "Not available",
    },
    {
      label: "Beta (vs. Market)",
      value:
        betaMetrics.value != null
          ? Number(betaMetrics.value).toFixed(2)
          : "Not available",
    },
    {
      label: "Data Reliability",
      value:
        reliabilityMetrics.score != null
          ? `${reliabilityMetrics.score}% (${reliabilityMetrics.label || "Unknown"})`
          : "Not available",
    },
  ];

  const tabs = [
    { id: "findings", label: "Research Findings", icon: "▤" },
    { id: "conflicts", label: "Conflicts & Gaps", icon: "♧" },
    { id: "outputs", label: "Agent Outputs", icon: "♙" },
    { id: "conclusion", label: "Final Conclusion", icon: "▣" },
  ];

  return (
    <main className="supervisor-page">

      {/* PAGE HEADER */}
      <header className="supervisor-header">
        <div className="supervisor-heading-icon">♧</div>

        <div className="supervisor-heading-text">
          <h1>Supervisor Agent</h1>
          <p>
            Multi-Agent Research Orchestration using LangGraph
          </p>
        </div>

        <span className="supervisor-module-badge">Module 7</span>
      </header>

      {/* RESEARCH FORM */}
      <section className="supervisor-card supervisor-request">
        <h3><span>▤</span> Research Request</h3>

        <form onSubmit={startResearch}>
          <label>
            Stock Ticker <b>*</b>
            <input
              value={ticker}
              onChange={(e) =>
                setTicker(e.target.value.toUpperCase())
              }
              placeholder="AMZN"
              required
            />
          </label>

          <label>
            Company Name
            <input
              value={companyName}
              onChange={(e) => setCompanyName(e.target.value)}
              placeholder="Amazon.com, Inc."
            />
          </label>

          <label>
            Market <b>*</b>
            <select
              value={market}
              onChange={(e) => setMarket(e.target.value)}
            >
              <option value="NASDAQ">NASDAQ</option>
              <option value="NYSE">NYSE</option>
              <option value="NSE">NSE</option>
              <option value="BSE">BSE</option>
            </select>
          </label>

          <label>
            Analysis Period <b>*</b>
            <select
              value={period}
              onChange={(e) => setPeriod(e.target.value)}
            >
              <option>1 Month</option>
              <option>3 Months</option>
              <option>6 Months</option>
              <option>1 Year</option>
              <option>5 Years</option>
            </select>
          </label>

          <button
            className="supervisor-start-button"
            type="submit"
            disabled={loading}
          >
            {loading ? "Processing..." : "▷ Start Research"}
          </button>
        </form>
      </section>

      {error && (
        <div className="supervisor-error">
          ⚠ {error}
        </div>
      )}

      {loading && (
        <div className="supervisor-loading">
          <span className="supervisor-spinner"></span>
          Supervisor is coordinating agents and validating results...
        </div>
      )}

      {/* EXECUTION WORKFLOW */}
      <section className="supervisor-card supervisor-workflow">
        <h3><span>▣</span> Execution Plan (Multi-Agent Workflow)</h3>

        <div className="supervisor-workflow-steps">
          {workflowSteps.map((step, index) => (
            <React.Fragment key={step.title}>
              <div className={`workflow-step ${step.color}`}>
                <span className="workflow-icon">{step.icon}</span>
                <strong>{step.title}</strong>
                <strong>{step.subtitle}</strong>
              </div>

              {index !== workflowSteps.length - 1 && (
                <span className="workflow-arrow">➜</span>
              )}
            </React.Fragment>
          ))}
        </div>
      </section>

      {/* PROGRESS AND SUMMARY */}
      <div className="supervisor-two-columns">

        <section className="supervisor-card">
          <h3><span>☷</span> Task Progress</h3>

          {progress.length > 0 ? (
            <div className="supervisor-progress-list">
              {progress.map((item, index) => {
                const status = getStatus(item);

                return (
                  <article
                    className="supervisor-progress-item"
                    key={index}
                  >
                    <span className={`progress-dot ${status}`}>
                      {status === "completed"
                        ? "✓"
                        : status === "failed"
                        ? "!"
                        : "•"}
                    </span>

                    <div className="progress-task">
                      <strong>{item.task || `Task ${index + 1}`}</strong>
                      <small>{item.detail || ""}</small>
                    </div>

                    <span className={`progress-badge ${status}`}>
                      {status}
                    </span>
                  </article>
                );
              })}
            </div>
          ) : (
            <div className="supervisor-empty">
              {loading
                ? "Waiting for agent progress..."
                : "Start research to view task progress."}
            </div>
          )}
        </section>

        <section className="supervisor-card">
          <h3>
            <span>▥</span> Research Summary – {ticker}
          </h3>
          
          <div className="supervisor-summary-list">
            {summaryMetrics.map((metric) => (
              <div className="summary-row" key={metric.label}>
                <strong>{metric.label}</strong>

                <span
                  className={
                    metric.type === "risk"
                      ? "risk-level-value"
                      : metric.label === "Data Reliability"
                      ? "reliability-value"
                      : ""
                  }
                >
                  {metric.value}
                </span>
              </div>
            ))}
          </div>

          {!report && (
            <p className="supervisor-summary-note">
              Risk metrics will appear after research is completed.
            </p>
          )}
        </section>
      </div>

      {/* RESULTS TABS */}
      <section className="supervisor-card supervisor-results">
        <div className="supervisor-tabs">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              className={activeTab === tab.id ? "active" : ""}
              onClick={() => setActiveTab(tab.id)}
              type="button"
            >
              <span>{tab.icon}</span>
              {tab.label}
            </button>
          ))}
        </div>

        <div className="supervisor-tab-content">

          {activeTab === "findings" && (
            <div className="supervisor-agent-grid">
              {agentInfo.map((agent) => {
                const value = findOutput(outputs, agent.key);
                const validationResult = getValidation(agent.key);

                return (
                  <article
                    className={`agent-result-card ${agent.color}`}
                    key={agent.key}
                  >
                    <h4>
                      <span>{agent.icon}</span>
                      {agent.title}
                    </h4>

                    <span className="agent-result-status">
                      {value ? "Result received" : "Awaiting results"}
                    </span>

                    <p>
                      {value
                        ? getText(value).slice(0, 260)
                        : "Analysis will be displayed here after the agent completes its task."}
                    </p>

                    {validationResult && (
                      <small>
                        Validation: {validationResult.status}
                      </small>
                    )}
                  </article>
                );
              })}
            </div>
          )}

          {activeTab === "conflicts" && (
            <div className="supervisor-tab-panel">
              <h4>Conflicts and Data Gaps</h4>

              {Object.keys(errors).length > 0 ? (
                <ul>
                  {Object.entries(errors).map(([name, message]) => (
                    <li key={name}>
                      <strong>{name}:</strong> {String(message)}
                    </li>
                  ))}
                </ul>
              ) : (
                <p>
                  {report
                    ? "No agent failures were recorded."
                    : "No conflict information is available yet."}
                </p>
              )}

              {Object.entries(validation).map(([name, item]) => (
                <p key={name}>
                  <strong>{name.replaceAll("_", " ")}:</strong>{" "}
                  {item.status}
                </p>
              ))}
            </div>
          )}

          {activeTab === "outputs" && (
            <div className="supervisor-tab-panel">
              <h4>Individual Agent Outputs</h4>

              {Object.keys(outputs).length > 0 ? (
                Object.entries(outputs).map(([name, value]) => (
                  <details key={name}>
                    <summary>{name.replaceAll("_", " ")}</summary>
                    <pre>{JSON.stringify(value, null, 2)}</pre>
                  </details>
                ))
              ) : (
                <p>Agent outputs will appear here after research.</p>
              )}
            </div>
          )}

          {activeTab === "conclusion" && (
            <div className="supervisor-tab-panel">
              <h4>Final Research Conclusion</h4>
              <p>
                {report?.conclusion ||
                  "The supervisor's final conclusion will appear here after all available analyses have been validated."}
              </p>
              {report?.disclaimer && (
                <small>{report.disclaimer}</small>
              )}
            </div>
          )}
        </div>
      </section>

      {/* FINAL REPORT */}
      <section className="supervisor-final-report">
        <div className="final-report-icon">▤</div>

        <div className="final-report-text">
          <h3>Final Research Report</h3>
          <p>
            {report
              ? "Your structured research report is ready."
              : "A comprehensive report will be available after research is completed."}
          </p>
        </div>

        <button
          onClick={downloadReport}
          disabled={!result?.report_id}
          className="supervisor-download-button"
        >
          ⇩ Download PDF Report
          <small>
            {result?.filename || "PDF report"}
          </small>
        </button>
      </section>

    </main>
  );
}
