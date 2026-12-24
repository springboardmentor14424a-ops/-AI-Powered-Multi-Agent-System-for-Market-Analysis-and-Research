import React, { useState } from "react";
import axios from "axios";

const EXAMPLES = [
    "Analyze Infosys stock and provide its financial performance, technical indicators, and recent news.",
    "Analyze TCS stock with fundamental analysis and recent news.",
    "Give me a full analysis of RELIANCE including risks."
];

const SupervisorPanel = ({ token }) => {
    const [request, setRequest] = useState(EXAMPLES[0]);
    const [ticker, setTicker] = useState("");
    const [market, setMarket] = useState("NSE");
    const [maxAttempts, setMaxAttempts] = useState(3);
    const [data, setData] = useState(null);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [isHovered, setIsHovered] = useState(false);

    const runSupervisor = async () => {
        if (request.trim().length < 3) {
            setError("Please describe what you want to research.");
            return;
        }

        try {
            setLoading(true);
            setError("");
            setData(null);

            const body = {
                request: request.trim(),
                market: market,
                max_attempts: Number(maxAttempts)
            };

            if (ticker.trim()) {
                body.ticker = ticker.trim();
            }

            const response = await axios.post(
                "http://127.0.0.1:8000/supervisor/analyze",
                body,
                {
                    headers: { Authorization: `Bearer ${token}` },
                    timeout: 180000
                }
            );

            setData(response.data);
        } catch (err) {
            console.error("Supervisor Error:", err);
            setError(
                err.response?.data?.detail ||
                "Unable to run the research workflow."
            );
        } finally {
            setLoading(false);
        }
    };

    const fmt = (value, digits = 2) =>
        value != null && Number.isFinite(Number(value))
            ? Number(value).toFixed(digits)
            : "N/A";

    const fmtDate = (value) => {
        if (!value) return "N/A";
        const date = new Date(value);
        return Number.isNaN(date.getTime())
            ? value
            : date.toLocaleDateString("en-IN", {
                day: "numeric",
                month: "short",
                year: "numeric"
            });
    };

    const statusStyle = (status) => {
        if (status === "completed" || status === "complete") return styles.good;
        if (status === "unavailable" || status === "failed") return styles.bad;
        if (status === "partial" || status === "retrying" || status === "needs_input")
            return styles.warn;
        return styles.neutral;
    };

    const sevStyle = (severity) => {
        if (severity === "High") return styles.bad;
        if (severity === "Medium") return styles.warn;
        return styles.good;
    };

    const sentimentStyle = (sentiment) => {
        if (sentiment === "Positive") return styles.good;
        if (sentiment === "Negative") return styles.bad;
        return styles.neutral;
    };

    const report = data?.report;

    const renderUnavailable = (sectionData) => (
        <div style={styles.emptyBox}>
            {sectionData.status === "not_requested"
                ? "This analysis was not part of the request."
                : sectionData.status === "not_configured"
                    ? sectionData.reason
                    : `Unavailable: ${sectionData.reason}`}
        </div>
    );

    return (
        <div style={styles.container}>
            <div style={styles.header}>
                <h2 style={styles.heading}>Research Supervisor</h2>
                <p style={styles.subtitle}>
                    Describe your research request. The supervisor plans the
                    work, assigns it to the specialist agents, validates and
                    retries their output, flags conflicts and builds the report.
                </p>
            </div>

            {/* INPUT */}
            <div style={styles.card}>
                <label style={styles.controlLabel}>Research request</label>
                <textarea
                    value={request}
                    onChange={(e) => setRequest(e.target.value)}
                    rows={3}
                    style={styles.textarea}
                />

                <div style={styles.exampleRow}>
                    {EXAMPLES.map((example) => (
                        <button
                            key={example}
                            onClick={() => setRequest(example)}
                            style={styles.exampleButton}
                        >
                            {example.length > 52
                                ? `${example.slice(0, 52)}...`
                                : example}
                        </button>
                    ))}
                </div>

                <div style={styles.controlBar}>
                    <div style={styles.inputGroup}>
                        <label style={styles.controlLabel}>
                            Ticker (optional)
                        </label>
                        <input
                            type="text"
                            value={ticker}
                            onChange={(e) => setTicker(e.target.value.toUpperCase())}
                            placeholder="e.g. INFY"
                            style={styles.input}
                        />
                    </div>

                    <div style={styles.inputGroup}>
                        <label style={styles.controlLabel}>Exchange</label>
                        <select
                            value={market}
                            onChange={(e) => setMarket(e.target.value)}
                            style={styles.input}
                        >
                            <option value="NSE">NSE</option>
                            <option value="BSE">BSE</option>
                            <option value="NYSE">NYSE</option>
                            <option value="NASDAQ">NASDAQ</option>
                        </select>
                    </div>

                    <div style={styles.inputGroup}>
                        <label style={styles.controlLabel}>Max attempts per agent</label>
                        <select
                            value={maxAttempts}
                            onChange={(e) => setMaxAttempts(e.target.value)}
                            style={styles.input}
                        >
                            {[1, 2, 3, 4, 5].map((n) => (
                                <option key={n} value={n}>{n}</option>
                            ))}
                        </select>
                    </div>

                    <button
                        onClick={runSupervisor}
                        disabled={loading}
                        onMouseEnter={() => setIsHovered(true)}
                        onMouseLeave={() => setIsHovered(false)}
                        style={{
                            ...styles.button,
                            ...(loading ? styles.buttonDisabled : {}),
                            ...(isHovered && !loading ? styles.buttonHover : {})
                        }}
                    >
                        {loading ? "Researching..." : "Run Research"}
                    </button>
                </div>
            </div>

            {loading && (
                <div style={styles.loadingBanner}>
                    The supervisor is running the agents one by one. This can
                    take up to a minute, longer if retries are needed...
                </div>
            )}

            {error && <div style={styles.errorBanner}>{error}</div>}

            {data && (
                <div style={styles.results}>
                    {/* STATUS */}
                    <div style={styles.card}>
                        <div style={styles.rowBetween}>
                            <h3 style={styles.cardTitle}>Workflow Status</h3>
                            <span style={{ ...styles.badge, ...statusStyle(data.status) }}>
                                {data.status.replace("_", " ")}
                            </span>
                        </div>
                        <p style={styles.text}>{data.message}</p>
                        <p style={styles.note}>
                            Completed in {fmt(data.elapsed_seconds, 1)} seconds
                        </p>
                    </div>

                    {/* UNDERSTANDING */}
                    {data.understanding && (
                        <div style={styles.card}>
                            <h3 style={styles.cardTitle}>How the request was understood</h3>
                            <div style={styles.chipRow}>
                                <span style={styles.chip}>
                                    Stock: <strong>{data.understanding.ticker || "Not found"}</strong>
                                </span>
                                <span style={styles.chip}>
                                    Exchange: <strong>{data.understanding.market}</strong>
                                </span>
                                {data.understanding.required_agents.map((a) => (
                                    <span key={a} style={{ ...styles.chip, ...styles.chipBlue }}>
                                        {a}
                                    </span>
                                ))}
                            </div>
                            {data.understanding.ticker_source && (
                                <p style={styles.note}>
                                    Symbol {data.understanding.ticker_source}.
                                </p>
                            )}
                            {data.understanding.notes.map((note) => (
                                <p key={note} style={styles.note}>{note}</p>
                            ))}
                        </div>
                    )}

                    {/* PLAN */}
                    {data.plan.length > 0 && (
                        <div style={styles.card}>
                            <h3 style={styles.cardTitle}>Execution Plan</h3>
                            {data.plan.map((step) => (
                                <div key={step.step} style={styles.planRow}>
                                    <span style={styles.stepNumber}>{step.step}</span>
                                    <span style={{ flex: 1 }}>{step.task}</span>
                                    <span style={styles.note}>{step.assigned_to}</span>
                                </div>
                            ))}
                        </div>
                    )}

                    {/* TASK TRACKER */}
                    {Object.keys(data.tasks).length > 0 && (
                        <div style={styles.card}>
                            <h3 style={styles.cardTitle}>Task Progress</h3>
                            {Object.entries(data.tasks).map(([agent, task]) => (
                                <div key={agent} style={styles.taskRow}>
                                    <div style={styles.rowBetween}>
                                        <strong>{task.label}</strong>
                                        <span style={{ ...styles.badge, ...statusStyle(task.status) }}>
                                            {task.status}
                                        </span>
                                    </div>
                                    <div style={styles.note}>
                                        Attempts: {task.attempts}/{task.max_attempts} |{" "}
                                        {fmt(task.duration_seconds, 1)}s
                                    </div>
                                    {task.reason && (
                                        <div style={styles.reasonText}>{task.reason}</div>
                                    )}
                                    {task.warnings.map((w) => (
                                        <div key={w} style={styles.warningText}>Note: {w}</div>
                                    ))}
                                </div>
                            ))}
                        </div>
                    )}

                    {/* CONFLICTS */}
                    {data.conflicts.length > 0 && (
                        <div style={styles.conflictBox}>
                            <div style={styles.rowBetween}>
                                <h3 style={styles.cardTitle}>Conflicting Findings</h3>
                                <span style={{ ...styles.badge, ...styles.warn }}>
                                    {data.agreement}
                                </span>
                            </div>
                            {data.conflicts.map((conflict, index) => (
                                <div key={index} style={styles.conflictItem}>
                                    <div style={styles.rowBetween}>
                                        <strong>{conflict.agents.join(" vs ")}</strong>
                                        <span style={{ ...styles.badge, ...sevStyle(conflict.severity) }}>
                                            {conflict.severity}
                                        </span>
                                    </div>
                                    <p style={styles.text}>{conflict.message}</p>
                                    <p style={styles.contextText}>{conflict.context}</p>
                                    <p style={styles.note}>{conflict.resolution}</p>
                                </div>
                            ))}
                        </div>
                    )}

                    {/* REPORT */}
                    {report && (
                        <>
                            <h3 style={styles.sectionHeading}>Research Report</h3>

                            <div style={styles.card}>
                                <h3 style={styles.cardTitle}>Company Overview</h3>
                                <div style={styles.chipRow}>
                                    <span style={styles.chip}>
                                        Company: <strong>{report.company_overview.company || "N/A"}</strong>
                                    </span>
                                    <span style={styles.chip}>
                                        Ticker: <strong>{report.company_overview.ticker}</strong>
                                    </span>
                                    <span style={styles.chip}>
                                        Sector: <strong>{report.company_overview.sector || "N/A"}</strong>
                                    </span>
                                    <span style={styles.chip}>
                                        Industry: <strong>{report.company_overview.industry || "N/A"}</strong>
                                    </span>
                                    <span style={styles.chip}>
                                        Latest price: <strong>{fmt(report.company_overview.latest_price)}</strong>
                                    </span>
                                </div>
                            </div>

                            <div style={styles.card}>
                                <h3 style={styles.cardTitle}>Summary of Findings</h3>
                                <ul style={styles.list}>
                                    {report.key_findings.map((finding) => (
                                        <li key={finding} style={{ marginBottom: "6px" }}>
                                            {finding}
                                        </li>
                                    ))}
                                </ul>
                            </div>

                            {/* FUNDAMENTAL */}
                            <div style={styles.card}>
                                <h3 style={styles.cardTitle}>Fundamental Analysis</h3>
                                {report.fundamental_analysis.status === "completed" ? (
                                    <>
                                        <p style={styles.text}>
                                            Prediction: <strong>{report.fundamental_analysis.data.prediction}</strong>
                                            {" "}| Decline probability:{" "}
                                            <strong>{fmt(report.fundamental_analysis.data.decline_probability, 1)}%</strong>
                                            {" "}| Financial year:{" "}
                                            <strong>{report.fundamental_analysis.data.financial_year}</strong>
                                        </p>
                                        <div style={styles.metricGrid}>
                                            {Object.entries(
                                                report.fundamental_analysis.data.financial_metrics || {}
                                            ).map(([key, value]) => (
                                                <div key={key} style={styles.metricBox}>
                                                    <span style={styles.note}>{key.replaceAll("_", " ")}</span>
                                                    <strong>{value != null ? fmt(value) : "N/A"}</strong>
                                                </div>
                                            ))}
                                        </div>
                                    </>
                                ) : renderUnavailable(report.fundamental_analysis)}
                            </div>

                            {/* TECHNICAL */}
                            <div style={styles.card}>
                                <h3 style={styles.cardTitle}>Technical Analysis</h3>
                                {report.technical_analysis.status === "completed" ? (
                                    <>
                                        <p style={styles.text}>
                                            {report.technical_analysis.data.analysis}
                                        </p>
                                        <div style={styles.metricGrid}>
                                            {[
                                                ["Trend", report.technical_analysis.data.trend],
                                                ["RSI", fmt(report.technical_analysis.data.indicators.rsi)],
                                                ["RSI status", report.technical_analysis.data.indicators.rsi_status],
                                                ["MACD status", report.technical_analysis.data.indicators.macd_status],
                                                ["SMA 20", fmt(report.technical_analysis.data.indicators.sma_20)],
                                                ["SMA 50", fmt(report.technical_analysis.data.indicators.sma_50)]
                                            ].map(([label, value]) => (
                                                <div key={label} style={styles.metricBox}>
                                                    <span style={styles.note}>{label}</span>
                                                    <strong>{value}</strong>
                                                </div>
                                            ))}
                                        </div>
                                    </>
                                ) : renderUnavailable(report.technical_analysis)}
                            </div>

                            {/* MARKET INSIGHTS */}
                            <div style={styles.card}>
                                <h3 style={styles.cardTitle}>Market Insights</h3>
                                {renderUnavailable(report.market_insights)}
                            </div>

                            {/* NEWS */}
                            <div style={styles.card}>
                                <h3 style={styles.cardTitle}>Recent News</h3>
                                {report.recent_news.status === "completed" ? (
                                    <>
                                        <p style={styles.text}>{report.recent_news.data.summary}</p>
                                        {report.recent_news.data.headlines.map((item) => (
                                            <div key={item.title} style={styles.newsRow}>
                                                <span style={{ ...styles.badge, ...sentimentStyle(item.sentiment) }}>
                                                    {item.sentiment}
                                                </span>
                                                <div>
                                                    <div style={styles.newsTitle}>
                                                        {item.title}
                                                        {item.uncertain && (
                                                            <span style={styles.uncertainTag}> (unconfirmed)</span>
                                                        )}
                                                    </div>
                                                    <div style={styles.note}>
                                                        {item.source} | {fmtDate(item.published_at)}{" "}
                                                        {item.url && (
                                                            <a
                                                                href={item.url}
                                                                target="_blank"
                                                                rel="noopener noreferrer"
                                                                style={styles.link}
                                                            >
                                                                Read source
                                                            </a>
                                                        )}
                                                    </div>
                                                </div>
                                            </div>
                                        ))}
                                    </>
                                ) : renderUnavailable(report.recent_news)}
                            </div>

                            {/* RISK */}
                            <div style={styles.card}>
                                <h3 style={styles.cardTitle}>Identified Risks</h3>
                                {report.risk_analysis.status === "completed" ? (
                                    <>
                                        <p style={styles.text}>
                                            Overall risk:{" "}
                                            <strong>
                                                {report.risk_analysis.data.risk_rating.level} (
                                                {report.risk_analysis.data.risk_rating.score}/100)
                                            </strong>{" "}
                                            | Reliability:{" "}
                                            <strong>
                                                {report.risk_analysis.data.reliability.level} (
                                                {report.risk_analysis.data.reliability.score}/100)
                                            </strong>{" "}
                                            | Volatility:{" "}
                                            <strong>
                                                {fmt(report.risk_analysis.data.volatility.annualized_volatility)}%
                                            </strong>{" "}
                                            | Max drawdown:{" "}
                                            <strong>
                                                {fmt(report.risk_analysis.data.drawdown.max_drawdown)}%
                                            </strong>
                                        </p>
                                        {[
                                            ...report.risk_analysis.data.market_risks,
                                            ...report.risk_analysis.data.financial_risks,
                                            ...report.risk_analysis.data.news_risks
                                        ].map((risk, index) => (
                                            <div key={index} style={styles.newsRow}>
                                                <span style={{ ...styles.badge, ...sevStyle(risk.severity) }}>
                                                    {risk.severity}
                                                </span>
                                                <div>
                                                    <div style={styles.newsTitle}>{risk.name}</div>
                                                    <div style={styles.note}>{risk.detail}</div>
                                                </div>
                                            </div>
                                        ))}
                                        <h4 style={styles.subHeading}>Scenarios (next ~3 months)</h4>
                                        <div style={styles.metricGrid}>
                                            {report.risk_analysis.data.scenarios.map((s) => (
                                                <div key={s.name} style={styles.metricBox}>
                                                    <span style={styles.note}>{s.name}</span>
                                                    <strong>
                                                        {s.price_low === s.price_high
                                                            ? fmt(s.price_low)
                                                            : `${fmt(s.price_low)} to ${fmt(s.price_high)}`}
                                                    </strong>
                                                    <span style={styles.note}>
                                                        {s.move_percent > 0 ? "+" : ""}
                                                        {fmt(s.move_percent)}%
                                                    </span>
                                                </div>
                                            ))}
                                        </div>
                                        <h4 style={styles.subHeading}>Limitations</h4>
                                        <ul style={styles.list}>
                                            {report.risk_analysis.data.uncertainty.map((n) => (
                                                <li key={n}>{n}</li>
                                            ))}
                                        </ul>
                                    </>
                                ) : renderUnavailable(report.risk_analysis)}
                            </div>

                            {report.unavailable_sections.length > 0 && (
                                <div style={styles.errorBanner}>
                                    <strong>Unavailable information</strong>
                                    <ul style={{ ...styles.list, color: "#dc2626" }}>
                                        {report.unavailable_sections.map((item) => (
                                            <li key={item.section}>
                                                {item.section}: {item.reason}
                                            </li>
                                        ))}
                                    </ul>
                                </div>
                            )}

                            <p style={styles.disclaimer}>{report.disclaimer}</p>
                        </>
                    )}

                    {/* TRACE */}
                    <details style={styles.card}>
                        <summary style={styles.summaryToggle}>
                            Supervisor activity log ({data.trace.length} events)
                        </summary>
                        {data.trace.map((event, index) => (
                            <div key={index} style={styles.traceRow}>
                                <span style={{
                                    ...styles.traceLevel,
                                    color: event.level === "error"
                                        ? "#dc2626"
                                        : event.level === "warning"
                                            ? "#b45309"
                                            : "#64748b"
                                }}>
                                    {event.level}
                                </span>
                                <span>{event.message}</span>
                            </div>
                        ))}
                    </details>
                </div>
            )}
        </div>
    );
};


const styles = {
    container: {
        padding: "32px 24px",
        maxWidth: "1280px",
        margin: "0 auto",
        color: "#30223A",
        backgroundColor: "#FAF7FC",
        fontFamily: "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
        width: "100%",
        boxSizing: "border-box",
        minHeight: "100vh"
    },
    header: { marginBottom: "24px" },
    heading: { fontSize: "26px", fontWeight: "700", margin: "0 0 6px 0", letterSpacing: "-0.02em", color: "#4C2365" },
    subtitle: { color: "#786B82", fontSize: "15px", margin: 0, lineHeight: "1.5" },
    card: {
        padding: "22px 24px",
        borderRadius: "14px",
        backgroundColor: "#FFFFFF",
        border: "1px solid #E9DDEC",
        boxShadow: "0 2px 8px rgba(76, 35, 101, 0.05)",
        marginBottom: "14px"
    },
    cardTitle: { fontSize: "17px", fontWeight: "700", margin: "0 0 12px 0", color: "#4C2365" },
    sectionHeading: { fontSize: "20px", fontWeight: "700", margin: "28px 0 14px 0", color: "#4C2365" },
    subHeading: { fontSize: "14px", fontWeight: "700", margin: "16px 0 8px 0", color: "#5B3475" },
    controlLabel: { display: "block", fontSize: "13px", fontWeight: "600", color: "#786B82", marginBottom: "6px" },
    textarea: {
        width: "100%",
        boxSizing: "border-box",
        padding: "12px 14px",
        borderRadius: "8px",
        border: "1px solid #DFD2E8",
        fontSize: "14px",
        fontFamily: "inherit",
        color: "#30223A",
        backgroundColor: "#FAF7FC",
        resize: "vertical"
    },
    exampleRow: { display: "flex", flexWrap: "wrap", gap: "8px", margin: "10px 0 16px 0" },
    exampleButton: {
        padding: "6px 12px",
        borderRadius: "999px",
        border: "1px solid #DCCBE7",
        backgroundColor: "#F7F2FA",
        color: "#5B3475",
        fontSize: "12px",
        cursor: "pointer"
    },
    controlBar: { display: "flex", flexWrap: "wrap", alignItems: "flex-end", gap: "16px" },
    inputGroup: { display: "flex", flexDirection: "column" },
    input: {
        padding: "10px 14px",
        borderRadius: "8px",
        border: "1px solid #DFD2E8",
        fontSize: "14px",
        color: "#30223A",
        backgroundColor: "#FAF7FC"
    },
    button: {
        padding: "11px 24px",
        borderRadius: "8px",
        border: "none",
        background: "linear-gradient(135deg, #4C2365, #7F5D99)",
        color: "#FFFFFF",
        fontSize: "14px",
        fontWeight: "600",
        cursor: "pointer",
        boxShadow: "0 4px 10px rgba(76, 35, 101, 0.18)"
    },
    buttonHover: { background: "linear-gradient(135deg, #3D1955, #6B408B)" },
    buttonDisabled: { background: "#C9BBD2", cursor: "not-allowed" },
    loadingBanner: {
        marginBottom: "14px",
        padding: "12px 16px",
        borderRadius: "10px",
        backgroundColor: "#F3EBF8",
        border: "1px solid #DCCBE7",
        color: "#5B3475",
        fontSize: "14px"
    },
    errorBanner: {
        marginBottom: "14px",
        padding: "12px 16px",
        borderRadius: "10px",
        backgroundColor: "#FFF1F2",
        border: "1px solid #F5C8CF",
        color: "#B4233A",
        fontSize: "14px"
    },
    results: { marginTop: "6px" },
    rowBetween: { display: "flex", justifyContent: "space-between", alignItems: "center", gap: "12px" },
    text: { fontSize: "14px", color: "#5B3475", lineHeight: "1.6", margin: "6px 0" },
    note: { fontSize: "12px", color: "#93839D", lineHeight: "1.5", margin: "4px 0 0 0" },
    contextText: { fontSize: "13px", color: "#92400E", lineHeight: "1.5", margin: "4px 0" },
    reasonText: { fontSize: "13px", color: "#DC2626", marginTop: "6px" },
    warningText: { fontSize: "12px", color: "#B45309", marginTop: "4px" },
    badge: { padding: "3px 10px", borderRadius: "999px", fontSize: "12px", fontWeight: "700", whiteSpace: "nowrap" },
    good: { backgroundColor: "#DCFCE7", color: "#15803D" },
    bad: { backgroundColor: "#FEE2E2", color: "#DC2626" },
    warn: { backgroundColor: "#FEF3C7", color: "#B45309" },
    neutral: { backgroundColor: "#F3EBF8", color: "#5B3475" },
    chipRow: { display: "flex", flexWrap: "wrap", gap: "8px" },
    chip: { padding: "5px 12px", borderRadius: "999px", backgroundColor: "#F3EBF8", color: "#5B3475", fontSize: "13px" },
    chipBlue: { backgroundColor: "#EDE2F4", color: "#4C2365", fontWeight: "600" },
    planRow: { display: "flex", alignItems: "center", gap: "12px", padding: "8px 0", borderBottom: "1px solid #F0E9F4", fontSize: "14px", color: "#5B3475" },
    stepNumber: {
        width: "26px", height: "26px", borderRadius: "999px", backgroundColor: "#5B3475",
        color: "#FFFFFF", display: "flex", alignItems: "center", justifyContent: "center",
        fontSize: "12px", fontWeight: "700", flexShrink: 0
    },
    taskRow: { padding: "12px 0", borderBottom: "1px solid #F0E9F4" },
    conflictBox: {
        padding: "18px 22px",
        borderRadius: "14px",
        backgroundColor: "#FFF9E9",
        border: "1px solid #FDE3A7",
        marginBottom: "14px"
    },
    conflictItem: { padding: "10px 0", borderTop: "1px solid #FDE3A7" },
    list: { margin: "6px 0 0 0", paddingLeft: "18px", fontSize: "13px", lineHeight: "1.55", color: "#5B3475" },
    metricGrid: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: "12px", marginTop: "10px" },
    metricBox: {
        display: "flex", flexDirection: "column", gap: "4px", padding: "12px 14px",
        borderRadius: "10px", backgroundColor: "#FAF7FC", border: "1px solid #E9DDEC", fontSize: "14px"
    },
    newsRow: { display: "flex", gap: "12px", alignItems: "flex-start", padding: "10px 0", borderBottom: "1px solid #F0E9F4" },
    newsTitle: { fontSize: "14px", fontWeight: "600", color: "#4C2365" },
    uncertainTag: { color: "#C2410C", fontWeight: "400", fontSize: "12px" },
    link: { color: "#6B3B88", fontWeight: "600", textDecoration: "none" },
    emptyBox: {
        padding: "14px", borderRadius: "10px", backgroundColor: "#FAF7FC",
        border: "1px dashed #CDBBD9", color: "#786B82", fontSize: "14px"
    },
    summaryToggle: { cursor: "pointer", fontWeight: "700", fontSize: "15px", color: "#4C2365" },
    traceRow: { display: "flex", gap: "10px", fontSize: "12px", padding: "5px 0", color: "#5B3475" },
    traceLevel: { width: "60px", fontWeight: "700", textTransform: "uppercase", flexShrink: 0 },
    disclaimer: { fontSize: "12px", color: "#A99AB2", lineHeight: "1.6", marginTop: "10px" }
};

export default SupervisorPanel;
